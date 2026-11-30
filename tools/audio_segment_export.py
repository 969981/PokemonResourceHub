"""Local batch rendering with exact PCM-and-loop deduplication."""
import hashlib
import json
import os
import tempfile
from pathlib import Path
if __package__:
    from .audio_mix_export import export
    from .audio_pcm_render import digest
    from .audio_pcm_validation import pcm_summary
    from .audio_mix_export import wav_loop
    from .import_audio_local import verify_loop_tags
else:
    from audio_mix_export import export
    from audio_pcm_render import digest
    from audio_pcm_validation import pcm_summary
    from audio_mix_export import wav_loop
    from import_audio_local import verify_loop_tags


def renderer_fingerprint():
    root=Path(__file__).resolve().parent
    names=("audio_segment_export.py","audio_mix_export.py","audio_pcm_render.py","audio_render_plan.py",
           "audio_clip_envelope.py","audio_gain_evaluator.py","audio_pcm_validation.py")
    return hashlib.sha256(json.dumps({n:digest(root/n) for n in names},sort_keys=True).encode()).hexdigest()


def plan_hash(spec):
    return hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def reuse_record(prior,spec,out,fmt,ffmpeg,ffprobe):
    """Recheck every pinned source and complete output PCM before local reuse."""
    try:
        if prior["status"]!="verified" or prior["plan_sha256"]!=plan_hash(spec):
            return False
        pins=spec["source_wav_sha256"]
        if set(pins)!=set(spec["sources"]) or any(digest(Path(p))!=pins[k] for k,p in spec["sources"].items()):
            return False
        name=prior["output"]
        if Path(name).name!=name or not name.endswith("."+fmt):
            return False
        path=out/name
        if path.is_symlink() or not path.is_file() or digest(path)!=prior["output_sha256"]:
            return False
        if pcm_summary(path,ffmpeg,ffprobe)!=prior["pcm"]:
            return False
        loop=spec.get("loop_frames")
        if prior["loop_frames"]!=loop:
            return False
        if fmt=="wav" and wav_loop(path)!=loop:
            return False
        if fmt=="flac" and loop is not None:
            verify_loop_tags(path,dict(start=loop[0],end=loop[1]),ffprobe)
        return True
    except Exception:
        return False


def render_batch(batch,out,fmt="flac",ffmpeg="ffmpeg",ffprobe="ffprobe",resume=False):
    if fmt not in ("wav","flac"):
        raise ValueError("unsupported lossless format")
    rows=batch["segments"]
    keys=[r["segment_object_key"] for r in rows]
    if not 1<=len(rows)<=4096 or batch["count"]!=len(rows) or len(set(keys))!=len(keys):
        raise ValueError("invalid segment batch")
    if any(type(k) is not int or k<=0 for k in keys):
        raise ValueError("invalid segment key")
    out=Path(out).resolve()
    out.mkdir(parents=True,exist_ok=resume)
    old={}
    manifest=out/"manifest.json"
    if resume and manifest.is_file():
        if manifest.is_symlink():
            raise ValueError("symlink manifest")
        doc=json.loads(manifest.read_text(encoding="utf-8"))
        if doc["format"]!=fmt or doc.get("renderer_fingerprint")!=renderer_fingerprint():
            raise ValueError("resume renderer or format mismatch; use new output directory")
        old={r["segment_object_key"]:r for r in doc["results"]}
    unique={}; records=[]
    for row in rows:
        key=row["segment_object_key"]
        record=dict(segment_object_key=key)
        if row["status"]!="planned":
            record.update(status="unresolved",error=row.get("error","no render plan"))
            records.append(record)
            continue
        try:
            spec=row["plan"]
            if spec.get("reference_evidence",{}).get("segment_object_key")!=key:
                raise ValueError("segment identity mismatch")
            record["plan_sha256"]=plan_hash(spec)
            prior=old.get(key)
            if prior is not None and reuse_record(prior,spec,out,fmt,ffmpeg,ffprobe):
                record=dict(prior,reused=True)
                pcm=record["pcm"]
                identity=(pcm["pcm_s16le_sha256"],pcm["sample_rate"],pcm["channels"],pcm["samples"],tuple(record["loop_frames"] or ()))
                if identity not in unique:
                    unique[identity]=record
                records.append(record)
                continue
            with tempfile.TemporaryDirectory(dir=out) as td:
                candidate=Path(td)/("render."+fmt)
                r=export(spec,candidate,ffmpeg,ffprobe)
                pcm=r["pcm_validation"]["output_pcm"]
                loop=r["plan"]["loop_frames"]
                identity=(pcm["pcm_s16le_sha256"],pcm["sample_rate"],pcm["channels"],pcm["samples"],tuple(loop or ()))
                if identity in unique:
                    prior=unique[identity]
                    name=prior["output"]
                    if digest(out/name)!=prior["output_sha256"]:
                        raise ValueError("canonical rendered output changed")
                    record["duplicate_of_segment"]=prior["segment_object_key"]
                else:
                    name=f"segment_{key}.{fmt}"
                    os.link(candidate,out/name)
                record.update(status="verified",output=name,output_sha256=digest(out/name),
                              pcm=pcm,loop_frames=loop,clipped_samples=r["clipped_samples"])
                if identity not in unique:
                    unique[identity]=record
        except Exception as exc:
            record.update(status="failed",error=f"{type(exc).__name__}: {exc}")
        records.append(record)
    verified=sum(r["status"]=="verified" for r in records)
    result=dict(format=fmt,count=len(rows),verified=verified,unique_outputs=len(unique),
                duplicate_segments=sum("duplicate_of_segment" in r and r["status"]=="verified" for r in records),
                complete=verified==len(rows),results=records,original_playback_verified=False,
                reused=sum(r.get("reused",False) for r in records),renderer_fingerprint=renderer_fingerprint())
    with tempfile.NamedTemporaryFile(dir=out,mode="w",encoding="utf-8",delete=False) as f:
        tmp=Path(f.name)
        json.dump(result,f,indent=2,allow_nan=False)
    try:
        if resume:
            tmp.replace(out/"manifest.json")
        else:
            os.link(tmp,out/"manifest.json")
    finally:
        tmp.unlink(missing_ok=True)
    return result


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("batch",type=Path)
    p.add_argument("output_directory",type=Path)
    p.add_argument("--format",choices=("wav","flac"),default="flac")
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--ffprobe",default="ffprobe")
    p.add_argument("--resume",action="store_true")
    a=p.parse_args()
    try:
        result=render_batch(json.loads(a.batch.read_text(encoding="utf-8")),a.output_directory,
                            a.format,a.ffmpeg,a.ffprobe,resume=a.resume)
    except (ValueError,KeyError,OSError,TypeError) as exc:
        p.error(str(exc))
    print(json.dumps(result,indent=2,allow_nan=False))
    return int(not result["complete"])

if __name__=="__main__":
    raise SystemExit(main())
