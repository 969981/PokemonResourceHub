"""Explicitly opted-in reference reconstruction of MusicSegments.

Uses the wwiser TXTP clip timing convention. Not verified against game runtime.
Finite repeats and amplitude envelopes are opt-in reference previews.
No event dispatch, state, filters, or inherited gain.
"""
import math
from collections import defaultdict
from pathlib import Path
import wave
if __package__:
    from .audio_render_plan import ms_to_frame, plan
    from .audio_pcm_render import digest
    from .audio_clip_envelope import native_envelope, repeat_parts
    from .audio_track_selection import select, variants
else:
    from audio_render_plan import ms_to_frame, plan
    from audio_pcm_render import digest
    from audio_clip_envelope import native_envelope, repeat_parts
    from audio_track_selection import select, variants


def clip_timing(clip,rate,source_frames):
    """No-repeat subset: positive begin trim and negative end trim."""
    play,begin,end,duration=(clip[k] for k in ("play_at_ms","begin_trim_ms",
                                             "end_trim_ms","source_duration_ms"))
    if not all(math.isfinite(v) for v in (play,begin,end,duration)):
        raise ValueError("nonfinite native timing")
    if begin<0 or end>0:
        raise ValueError("repeat extension unsupported")
    if duration<=0 or begin>=duration+end:
        raise ValueError("empty native clip")
    declared=ms_to_frame(duration,rate)
    if abs(declared-source_frames)>1:
        raise ValueError("native source duration disagrees with PCM")
    first=ms_to_frame(begin,rate)
    last=min(source_frames,ms_to_frame(duration+end,rate))
    at=ms_to_frame(play+begin,rate)
    if first>=last:
        raise ValueError("empty sample interval")
    return dict(source_start=first,at=at,frames=last-first)


def segment_plan(report,segment_key,source_map,gains_db,rate,channels,
                 *,accept_reference=False,loop_cues=False,extended_clips=False,selection=None):
    """Build a preview plan only when all child clips have explicit local PCM/gain."""
    if not accept_reference:
        raise ValueError("reference reconstruction requires explicit opt-in")
    c=report["music_composition"]
    def rows(table,key):
        return [r for r in c[table] if r["object_key"]==key]
    segments=rows("segments",segment_key)
    if len(segments)!=1 or segments[0]["status"]!="unique_suffix_candidate":
        raise ValueError("unresolved segment")
    s=segments[0]
    duration=ms_to_frame(s["duration_ms"],rate)
    entry=ms_to_frame(s["entry_ms"],rate)
    exit=ms_to_frame(s["exit_ms"],rate)
    if not 0<=entry<exit<=duration:
        raise ValueError("invalid entry/exit cues")
    markers=rows("markers",segment_key)
    for mid,expected in ((0x0298DF12,entry),(0x5BBBD648,exit)):
        matched=[m for m in markers if m["marker_id"]==mid]
        if len(matched)!=1 or ms_to_frame(matched[0]["position_ms"],rate)!=expected:
            raise ValueError("ambiguous or inconsistent entry/exit marker")
    if rows("stingers",segment_key):
        raise ValueError("segment stingers require runtime context")
    children=rows("children",segment_key)
    keys=[r["target_object_key"] for r in children]
    if not keys or None in keys or len(set(keys))!=len(keys):
        raise ValueError("unresolved or duplicate child track")
    if set(gains_db)!=set(keys):
        raise ValueError("explicit gain required for every child track")
    clips=[]; paths={}; metadata={}; evidence=[]; selections=[]; switch_values={}
    selection=selection or {}
    if not set(selection)<=set(keys):
        raise ValueError("selection references non-child track")
    for key in keys:
        tracks=rows("tracks",key)
        if len(tracks)!=1:
            raise ValueError("missing or ambiguous track")
        track=tracks[0]
        node=track.get("parameter_node",{})
        chosen=select(track,selection.get(key))
        if chosen["mode"]=="Switch":
            group=(chosen["group_type_raw"],chosen["group_id"])
            if group in switch_values and switch_values[group]!=chosen["value"]:
                raise ValueError("inconsistent switch group context")
            switch_values[group]=chosen["value"]
        selections.append(dict(track_object_key=key,**chosen))
        autos=rows("automation",key)
        if track.get("automation_status")!="parsed" or track.get("automation_count")!=len(autos):
            raise ValueError("incomplete clip automation")
        if autos and not extended_clips:
            raise ValueError("clip automation unsupported without extended preview")
        by_clip=defaultdict(list)
        if autos:
            points=rows("automation_points",key)
            ids=[a["automation_index"] for a in autos]
            if len(set(ids))!=len(ids) or any(p["automation_index"] not in ids for p in points):
                raise ValueError("ambiguous automation association")
            for a in autos:
                ps=sorted((p for p in points if p["automation_index"]==a["automation_index"]),key=lambda p:p["point_index"])
                if not ps or any(p["clip_index"]!=a["clip_index"] for p in ps) or [p["point_index"] for p in ps]!=list(range(len(ps))):
                    raise ValueError("incomplete automation points")
                if a.get("point_count",len(ps))!=len(ps):
                    raise ValueError("automation point count mismatch")
                by_clip[a["clip_index"]].append(native_envelope(a["type_raw"],ps,rate))
        if any(node.get(field) for field in ("state_properties","state_groups","rtpc_curves","effects","metadata","property_ranges")):
            raise ValueError("dynamic or ranged track parameters unsupported")
        # Explicit gain may represent a user-supplied preview choice, not inherited gain.
        track_clips=rows("clips",key)
        if not track_clips or any(type(c["subtrack_id"]) is not int or not 0<=c["subtrack_id"]<track["subtrack_count"] for c in track_clips):
            raise ValueError("invalid track clip association")
        if any(i not in {clip["clip_index"] for clip in track_clips} for i in by_clip):
            raise ValueError("automation references missing clip")
        for clip in track_clips:
            if clip["subtrack_id"] not in chosen["selected"]:
                continue
            if clip["association_status"]!="unique_source" or clip.get("event_id"):
                raise ValueError("unresolved or event clip")
            sha=clip.get("payload_sha256")
            if clip.get("payload_status")!="decoded" or not sha or sha not in source_map:
                raise ValueError("decoded payload identity required")
            src=source_map[sha]
            if sha not in metadata:
                path=Path(src["path"]).resolve()
                pcm_hash=digest(path)
                if pcm_hash!=src["wav_sha256"]:
                    raise ValueError("PCM WAV identity mismatch")
                with wave.open(str(path),"rb") as w:
                    if (w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getcomptype())!=(rate,channels,2,"NONE"):
                        raise ValueError("PCM format mismatch")
                    metadata[sha]=dict(rate=rate,channels=channels,frames=w.getnframes())
                paths[sha]=str(path)
            if extended_clips:
                origin,parts=repeat_parts(clip,rate,metadata[sha]["frames"])
            else:
                timing=clip_timing(clip,rate,metadata[sha]["frames"])
                origin,parts=timing["at"],[timing]
            active=[p for p in parts if p["at"]+p["frames"]>0 and p["at"]<duration]
            if not active:
                raise ValueError("clip outside segment")
            for timing in active:
                row=dict(source=sha,gain_db=gains_db[key],**timing)
                if by_clip[clip["clip_index"]]:
                    row.update(envelopes=by_clip[clip["clip_index"]],envelope_origin=origin)
                clips.append(row)
                evidence.append(dict(track_object_key=key,clip_index=clip["clip_index"],
                                     media_sha256=sha,wav_sha256=src["wav_sha256"],**timing))
                if len(clips)>4096:
                    raise ValueError("expanded clip limit")
    if not clips and not any(s["mode"]!="Normal" for s in selections):
        raise ValueError("no playable clips")
    loop=[entry,exit] if loop_cues else None
    plan(rate,channels,duration,metadata,clips,loop)
    return dict(rate=rate,channels=channels,frames=duration,sources=paths,clips=clips,
                loop_frames=loop,source_wav_sha256={sha:source_map[sha]["wav_sha256"] for sha in paths},
                reference_evidence=dict(segment_object_key=segment_key,
                entry_frame=entry,exit_frame=exit,clip_timing=evidence,track_selection=selections,
                loop_is_user_selected=bool(loop_cues),original_playback_verified=False,
                inherited_gain_calculated=False))


def variant_plans(report,segment_key,source_map,gains_db,rate,channels,*,accept_reference=False,
                  extended_clips=False,loop_cues=False,limit=256):
    if not accept_reference:
        raise ValueError("reference reconstruction requires explicit opt-in")
    c=report["music_composition"]
    keys=[r["target_object_key"] for r in c["children"] if r["object_key"]==segment_key]
    tracks=[r for r in c["tracks"] if r["object_key"] in keys]
    if not keys or None in keys or len(set(keys))!=len(keys) or len(tracks)!=len(keys):
        raise ValueError("unresolved variant tracks")
    result=[]
    for i,context in enumerate(variants(tracks,limit)):
        spec=segment_plan(report,segment_key,source_map,gains_db,rate,channels,
                          accept_reference=True,extended_clips=extended_clips,
                          loop_cues=loop_cues,selection=context)
        result.append(dict(variant_index=i,selection=context,plan=spec))
    return dict(variants=result,count=len(result),original_playback_verified=False)


def main():
    import argparse
    import json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit",type=Path)
    p.add_argument("mapping",type=Path,help="JSON sources, gains_db, rate, channels")
    p.add_argument("--segment-key",type=int,required=True)
    p.add_argument("--accept-reference",action="store_true")
    p.add_argument("--loop-cues",action="store_true")
    p.add_argument("--extended-clips",action="store_true")
    p.add_argument("--variants",action="store_true")
    p.add_argument("--variant-limit",type=int,default=256)
    a=p.parse_args()
    try:
        report=json.loads(a.audit.read_text(encoding="utf-8"))
        mapping=json.loads(a.mapping.read_text(encoding="utf-8"))
        args=(report,a.segment_key,mapping["sources"],{int(k):v for k,v in mapping["gains_db"].items()},
              mapping["rate"],mapping["channels"])
        kw=dict(accept_reference=a.accept_reference,loop_cues=a.loop_cues,extended_clips=a.extended_clips)
        if a.variants:
            if mapping.get("selection"):
                raise ValueError("variant matrix excludes explicit selection")
            spec=variant_plans(*args,**kw,limit=a.variant_limit)
        else:
            spec=segment_plan(*args,**kw,selection={int(k):v for k,v in mapping.get("selection",{}).items()})
    except (ValueError,KeyError,OSError,wave.Error) as exc:
        p.error(str(exc))
    print(json.dumps(spec,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
