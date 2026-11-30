"""Join explicit segment preview plans without guessing native playlist transitions."""
from pathlib import Path
if __package__:
    from .audio_render_plan import integer, MAX_RATE, MAX_CHANNELS, MAX_SECONDS, MAX_CLIPS
else:
    from audio_render_plan import integer, MAX_RATE, MAX_CHANNELS, MAX_SECONDS, MAX_CLIPS


def concatenate(segments, *, cue_only=False, loop_segments=None):
    """Join selected segment windows in supplied order, preserving clip-local envelopes.

    No transition overlap, automatic repeats, gain inheritance or native playlist traversal.
    loop_segments optionally selects an explicit half-open range of segment indices.
    """
    if not segments or len(segments)>MAX_CLIPS:
        raise ValueError("invalid segment count")
    rate=integer(segments[0]["rate"],"rate",1,MAX_RATE)
    channels=integer(segments[0]["channels"],"channels",1,MAX_CHANNELS)
    sources={}; hashes={}; clips=[]; boundaries=[]; cursor=0
    for i,s in enumerate(segments):
        if (s["rate"],s["channels"])!=(rate,channels):
            raise ValueError("segment format mismatch")
        frames=integer(s["frames"],"segment frames",1,rate*MAX_SECONDS)
        evidence=s.get("reference_evidence",{})
        lo,hi=(evidence["entry_frame"],evidence["exit_frame"]) if cue_only else (0,frames)
        integer(lo,"segment start",0,frames-1)
        integer(hi,"segment end",lo+1,frames)
        pins=s.get("source_wav_sha256")
        if pins is None or set(pins)!=set(s["sources"]):
            raise ValueError("segment source hash pins required")
        for sid,path in s["sources"].items():
            path=str(Path(path).resolve())
            h=pins[sid]
            if not isinstance(h,str) or len(h)!=64 or any(c not in "0123456789abcdef" for c in h):
                raise ValueError("invalid source hash")
            if sid in sources and (sources[sid]!=path or hashes[sid]!=h):
                raise ValueError("conflicting source identity")
            sources[sid]=path
            hashes[sid]=h
        boundaries.append(dict(segment_index=i,segment_object_key=evidence.get("segment_object_key"),
                               source_window=[lo,hi],output_window=[cursor,cursor+hi-lo],
                               track_selection=evidence.get("track_selection",[])))
        for c in s["clips"]:
            if c["source"] not in s["sources"]:
                raise ValueError("unknown segment source")
            at=integer(c["at"],"clip start",-rate*MAX_SECONDS,frames-1)
            length=integer(c["frames"],"clip frames",1)
            start=integer(c["source_start"],"source start")
            a=max(lo,at); b=min(hi,at+length)
            if a>=b:
                continue
            row=dict(c,source_start=start+a-at,at=cursor+a-lo,frames=b-a)
            if "envelopes" in row:
                origin=integer(c.get("envelope_origin",at),"envelope origin",-rate*MAX_SECONDS,at)
                row["envelope_origin"]=cursor+origin-lo
            clips.append(row)
            if len(clips)>MAX_CLIPS:
                raise ValueError("playlist clip limit")
        cursor+=hi-lo
        if cursor>rate*MAX_SECONDS:
            raise ValueError("playlist duration limit")
    loop=None
    if loop_segments is not None:
        first,last=loop_segments
        integer(first,"loop first segment",0,len(boundaries)-1)
        integer(last,"loop end segment",first+1,len(boundaries))
        loop=[boundaries[first]["output_window"][0],boundaries[last-1]["output_window"][1]]
    return dict(rate=rate,channels=channels,frames=cursor,sources=sources,
                source_wav_sha256=hashes,clips=clips,loop_frames=loop,
                reference_evidence=dict(segment_boundaries=boundaries,cue_only=bool(cue_only),
                  loop_is_user_selected=loop is not None,policy="explicit_segment_order",
                  native_transitions_applied=False,original_playback_verified=False))


def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plans",type=Path,nargs="+")
    p.add_argument("--cue-only",action="store_true")
    p.add_argument("--loop-segments",nargs=2,type=int)
    a=p.parse_args()
    try:
        result=concatenate([json.loads(f.read_text(encoding="utf-8")) for f in a.plans],
                           cue_only=a.cue_only,loop_segments=a.loop_segments)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        p.error(str(exc))
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
