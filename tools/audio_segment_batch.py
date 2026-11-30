"""Prepare reference segment plans using automatically verified local audio sources."""
import json
from pathlib import Path
if __package__:
    from .audio_source_mapping import build_map
    from .audio_segment_renderer import segment_plan
else:
    from audio_source_mapping import build_map
    from audio_segment_renderer import segment_plan


def prepare(report,decoded_root,wav_root,contexts,*,extended_clips=False,loop_cues=False,
            ffmpeg="ffmpeg",ffprobe="ffprobe"):
    """Contexts explicitly provide per-track gain, format and dynamic selections."""
    if not 1<=len(contexts)<=4096:
        raise ValueError("invalid segment context count")
    c=report["music_composition"]
    result=[]
    for key,ctx in sorted(contexts.items()):
        record=dict(segment_object_key=key)
        try:
            children={r["target_object_key"] for r in c["children"] if r["object_key"]==key}
            if not children or None in children:
                raise ValueError("unresolved segment children")
            # Conservative: verify every decoded clip candidate in the selected segment,
            # even if a dynamic selection would not use it.
            hashes={r["payload_sha256"] for r in c["clips"] if r["object_key"] in children
                    and r.get("payload_status")=="decoded" and r.get("payload_sha256")}
            source_map=build_map(report,decoded_root,wav_root,required_hashes=hashes,
                                 ffmpeg=ffmpeg,ffprobe=ffprobe)
            spec=segment_plan(report,key,source_map["sources"],
                              {int(k):v for k,v in ctx["gains_db"].items()},
                              ctx["rate"],ctx["channels"],accept_reference=True,
                              extended_clips=extended_clips,loop_cues=loop_cues,
                              selection={int(k):v for k,v in ctx.get("selection",{}).items()})
            record.update(status="planned",plan=spec,source_provenance=source_map["provenance"])
        except Exception as exc:
            record.update(status="unresolved",error=f"{type(exc).__name__}: {exc}")
        result.append(record)
    return dict(segments=result,count=len(result),planned=sum(r["status"]=="planned" for r in result),
                original_playback_verified=False)


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit",type=Path)
    p.add_argument("decoded_root",type=Path)
    p.add_argument("wav_root",type=Path)
    p.add_argument("contexts",type=Path)
    p.add_argument("--accept-reference",action="store_true")
    p.add_argument("--extended-clips",action="store_true")
    p.add_argument("--loop-cues",action="store_true")
    a=p.parse_args()
    if not a.accept_reference:
        p.error("explicit reference opt-in required")
    try:
        report=json.loads(a.audit.read_text(encoding="utf-8"))
        contexts={int(k):v for k,v in json.loads(a.contexts.read_text(encoding="utf-8")).items()}
        result=prepare(report,a.decoded_root,a.wav_root,contexts,
                       extended_clips=a.extended_clips,loop_cues=a.loop_cues)
    except (ValueError,KeyError,OSError) as exc:
        p.error(str(exc))
    print(json.dumps(result,indent=2,allow_nan=False))
    return int(result["planned"]!=result["count"])

if __name__=="__main__":
    raise SystemExit(main())
