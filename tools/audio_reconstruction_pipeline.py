"""Unified local reference reconstruction pipeline; no network or publishing."""
import json
import os
import tempfile
from pathlib import Path
if __package__:
    from .audio_segment_coverage import assess,static_contexts
    from .audio_segment_batch import prepare
    from .audio_segment_export import render_batch
    from .audio_pcm_render import digest
else:
    from audio_segment_coverage import assess,static_contexts
    from audio_segment_batch import prepare
    from audio_segment_export import render_batch
    from audio_pcm_render import digest


def write_json(path,doc):
    with tempfile.NamedTemporaryFile(dir=path.parent,mode="w",encoding="utf-8",delete=False) as f:
        tmp=Path(f.name)
        json.dump(doc,f,indent=2,allow_nan=False)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def run(audit,decoded_root,out,*,gain_db,fmt="flac",resume=False,ffmpeg="ffmpeg",ffprobe="ffprobe"):
    audit=Path(audit).resolve()
    decoded_root=Path(decoded_root).resolve()
    out=Path(out).resolve()
    if decoded_root==out or decoded_root in out.parents or out in decoded_root.parents:
        raise ValueError("input and output trees must be separate")
    if out in audit.parents:
        raise ValueError("audit must be outside pipeline output")
    if fmt not in ("wav","flac"):
        raise ValueError("lossless output required")
    report=json.loads(audit.read_text(encoding="utf-8"))
    identity=dict(audit_sha256=digest(audit),game=report.get("game"),version=report.get("version"),
                  revision=report.get("revision"),gain_db=gain_db,format=fmt)
    out.mkdir(parents=True,exist_ok=resume)
    pin=out/"pipeline_identity.json"
    if pin.exists():
        if not resume or pin.is_symlink() or json.loads(pin.read_text(encoding="utf-8"))!=identity:
            raise ValueError("pipeline identity mismatch; use a new output directory")
    else:
        if any(out.iterdir()):
            raise ValueError("cannot resume unpinned output directory")
        write_json(pin,identity)
    coverage=assess(report)
    contexts=static_contexts(coverage,gain_db)
    write_json(out/"coverage.json",coverage)
    write_json(out/"contexts.json",contexts)
    if contexts:
        batch=prepare(report,decoded_root,out/"pcm",contexts,extended_clips=True,ffmpeg=ffmpeg,ffprobe=ffprobe)
        write_json(out/"segments.json",batch)
        rendered=render_batch(batch,out/"music",fmt,ffmpeg,ffprobe,resume=resume)
    else:
        batch=dict(segments=[],count=0,planned=0)
        rendered=dict(count=0,verified=0,unique_outputs=0,complete=False,reused=0)
        write_json(out/"segments.json",batch)
    result=dict(**identity,segment_count=coverage["segment_count"],coverage=coverage["status_counts"],
                static_candidates=len(contexts),planned=batch["planned"],verified=rendered["verified"],
                unique_outputs=rendered["unique_outputs"],reused=rendered.get("reused",0),
                complete_static_candidates=bool(contexts) and rendered["complete"],
                complete_all_segments=bool(contexts) and rendered["verified"]==coverage["segment_count"],
                original_playback_verified=False)
    write_json(out/"pipeline_summary.json",result)
    return result


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit",type=Path)
    p.add_argument("decoded_root",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--uniform-preview-gain-db",type=float,required=True)
    p.add_argument("--format",choices=("wav","flac"),default="flac")
    p.add_argument("--resume",action="store_true")
    a=p.parse_args()
    try:
        r=run(a.audit,a.decoded_root,a.output,gain_db=a.uniform_preview_gain_db,fmt=a.format,resume=a.resume)
    except (ValueError,KeyError,OSError,TypeError) as exc:
        p.error(str(exc))
    print(json.dumps(r,indent=2,allow_nan=False))
    return int(not r["complete_static_candidates"])

if __name__=="__main__":
    raise SystemExit(main())
