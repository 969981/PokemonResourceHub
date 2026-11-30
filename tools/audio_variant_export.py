"""Local-only batch export of explicitly generated reference variant plans."""
import hashlib
import json
import os
import tempfile
from pathlib import Path
if __package__:
    from .audio_mix_export import export
else:
    from audio_mix_export import export


def batch_export(matrix,out,fmt="flac",ffmpeg="ffmpeg",ffprobe="ffprobe"):
    if fmt not in ("wav","flac"):
        raise ValueError("unsupported format")
    rows=matrix["variants"]
    if not 1<=len(rows)<=4096 or matrix["count"]!=len(rows):
        raise ValueError("invalid variant matrix size")
    if [row["variant_index"] for row in rows]!=list(range(len(rows))):
        raise ValueError("variant indices must be contiguous")
    out=Path(out).resolve()
    # A new directory is an explicit batch boundary; no overwrites or implicit resume.
    out.mkdir(parents=True,exist_ok=False)
    results=[]
    for row in rows:
        index=row["variant_index"]
        spec=row["plan"]
        name=f"variant_{index:04d}.{fmt}"
        record=dict(variant_index=index,selection=row["selection"],output=name,
                    plan_sha256=hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest())
        try:
            result=export(spec,out/name,ffmpeg,ffprobe)
            record.update(status="verified",output_sha256=result["output_sha256"],
                          pcm_validation=result["pcm_validation"],
                          loop_frames=result["plan"]["loop_frames"],
                          loop_storage=result["loop_storage"],clipped_samples=result["clipped_samples"])
        except Exception as exc:
            # Preserve earlier verified outputs, distinguish failures, never imply completeness.
            record.update(status="failed",error=f"{type(exc).__name__}: {exc}")
        results.append(record)
    manifest=dict(format=fmt,count=len(rows),verified=sum(r["status"]=="verified" for r in results),
                  results=results,original_playback_verified=False)
    manifest["complete"]=manifest["verified"]==manifest["count"]
    with tempfile.NamedTemporaryFile(dir=out,mode="w",encoding="utf-8",delete=False) as f:
        tmp=Path(f.name)
        json.dump(manifest,f,indent=2,allow_nan=False)
    try:
        os.link(tmp,out/"manifest.json")
    finally:
        tmp.unlink(missing_ok=True)
    return manifest


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("matrix",type=Path)
    p.add_argument("output_directory",type=Path)
    p.add_argument("--format",choices=("wav","flac"),default="flac")
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--ffprobe",default="ffprobe")
    a=p.parse_args()
    try:
        result=batch_export(json.loads(a.matrix.read_text(encoding="utf-8")),
                            a.output_directory,a.format,a.ffmpeg,a.ffprobe)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        p.error(str(exc))
    print(json.dumps(result,indent=2,allow_nan=False))
    return 0 if result["complete"] else 1


if __name__=="__main__":
    raise SystemExit(main())
