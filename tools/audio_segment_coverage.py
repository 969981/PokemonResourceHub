"""Static readiness audit for reference segment reconstruction, not runtime coverage."""
from collections import Counter,defaultdict
import math
import re

def assess(report):
    c=report["music_composition"]
    grouped={}
    for name in ("segments","children","tracks","clips","markers","stingers","automation"):
        index=defaultdict(list)
        for row in c[name]:
            index[row["object_key"]].append(row)
        grouped[name]=index
    decoded=defaultdict(list)
    for row in report["entries"]:
        if row.get("status")=="decoded":
            decoded[row.get("media_sha256")].append(row)
    keys=set(grouped["segments"])
    keys.update(o["object_key"] for o in report.get("music_event_graph",{}).get("objects",[]) if o["object_type"]==10)
    results=[]
    for key in sorted(keys):
        reasons=set(); contexts=set(); formats=set(); media=set()
        ss=grouped["segments"][key]
        if len(ss)!=1 or ss[0].get("status")!="unique_suffix_candidate":
            reasons.add("unresolved_segment")
        else:
            s=ss[0]
            try:
                if not all(math.isfinite(s[k]) for k in ("entry_ms","exit_ms","duration_ms")) or not 0<=s["entry_ms"]<s["exit_ms"]<=s["duration_ms"]:
                    reasons.add("invalid_cues")
                for mid,field in ((0x0298DF12,"entry_ms"),(0x5BBBD648,"exit_ms")):
                    matches=[m for m in grouped["markers"][key] if m["marker_id"]==mid]
                    if len(matches)!=1 or matches[0]["position_ms"]!=s[field]:
                        reasons.add("invalid_cues")
            except (KeyError,TypeError,ValueError):
                reasons.add("invalid_cues")
        if grouped["stingers"][key]:
            reasons.add("stingers")
        child=[r.get("target_object_key") for r in grouped["children"][key]]
        if not child or None in child or len(set(child))!=len(child):
            reasons.add("unresolved_children")
        for k in set(child)-{None}:
            ts=grouped["tracks"][k]
            if len(ts)!=1:
                reasons.add("unresolved_track")
                continue
            t=ts[0]; n=t.get("parameter_node",{})
            if n.get("status")!="standard_subset_exact_end":
                reasons.add("unresolved_track_parameters")
            mode=n.get("track_type")
            if mode in ("Random","Sequence","Switch"):
                contexts.add("track_selection")
            elif mode!="Normal":
                reasons.add("unsupported_track_mode")
            if any(n.get(f) for f in ("state_properties","state_groups","rtpc_curves","effects","metadata","property_ranges")):
                reasons.add("dynamic_parameters_or_effects")
            autos=grouped["automation"][k]
            if t.get("automation_status")!="parsed" or t.get("automation_count")!=len(autos):
                reasons.add("unresolved_automation")
            if any(a.get("type_raw") not in (0,3,4) for a in autos):
                reasons.add("unsupported_filter")
            if autos:
                contexts.add("extended_clips")
            clips=grouped["clips"][k]
            count=t.get("subtrack_count")
            if type(count) is not int or count<=0 or not clips or (mode=="Normal" and count!=1):
                reasons.add("invalid_subtracks")
            for clip in clips:
                if type(count) is not int or type(clip.get("subtrack_id")) is not int or not 0<=clip["subtrack_id"]<count:
                    reasons.add("invalid_subtracks")
                if clip.get("association_status")!="unique_source" or clip.get("event_id"):
                    reasons.add("event_or_unresolved_clip")
                if clip.get("begin_trim_ms",0)<0 or clip.get("end_trim_ms",0)>0:
                    contexts.add("extended_clips")
                sha=clip.get("payload_sha256")
                if clip.get("payload_status")!="decoded" or not isinstance(sha,str) or not re.fullmatch(r"[0-9a-f]{64}",sha):
                    reasons.add("missing_decoded_source")
                    continue
                media.add(sha)
                rows=decoded[sha]
                if not rows:
                    reasons.add("missing_audit_row")
                    continue
                for r in rows:
                    try:
                        v=r["pcm_validation"]; p=v["output_pcm"]
                        fields=("sample_rate","channels","samples","pcm_s16le_sha256")
                        if r["output_format"] not in ("wav","flac") or v["status"]!="pcm_exact" or r["selected_payload"]["media_sha256"]!=sha or r["selected_payload"]["completeness"]!="full_riff_candidate" or any(p[f]!=v["decoder_pcm"][f] for f in fields):
                            raise ValueError("unverified")
                        formats.add((p["sample_rate"],p["channels"]))
                    except (KeyError,TypeError,ValueError):
                        reasons.add("unverified_lossless_source")
        if len(formats)>1:
            reasons.add("mixed_source_formats")
        if not formats:
            reasons.add("no_verified_source_format")
        if reasons:
            status="blocked"
        elif "track_selection" in contexts:
            status="selection_required"
        else:
            status="static_candidate"
        results.append(dict(segment_object_key=key,status=status,blockers=sorted(reasons),
                            context_requirements=sorted(contexts|{"explicit_track_gains"}),
                            track_object_keys=sorted(set(child)-{None}),media_count=len(media),
                            source_formats=[dict(rate=r,channels=c) for r,c in sorted(formats)]))
    return dict(segment_count=len(results),status_counts=dict(Counter(r["status"] for r in results)),
                blocker_counts=dict(Counter(b for r in results for b in r["blockers"])),
                segments=results,files_reverified=False,original_playback_verified=False,
                coverage_kind="static_conservative_all_subtracks")


def static_contexts(coverage,gain_db):
    """Explicit uniform preview gain, never an inferred original gain."""
    if not math.isfinite(gain_db) or not -120<=gain_db<=24:
        raise ValueError("invalid preview gain")
    return {r["segment_object_key"]:dict(**r["source_formats"][0],
                gains_db={str(k):gain_db for k in r["track_object_keys"]})
            for r in coverage["segments"] if r["status"]=="static_candidate"}


def main():
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit",type=Path)
    p.add_argument("--uniform-preview-gain-db",type=float)
    a=p.parse_args()
    try:
        r=assess(json.loads(a.audit.read_text(encoding="utf-8")))
        if a.uniform_preview_gain_db is not None:
            r=static_contexts(r,a.uniform_preview_gain_db)
    except (ValueError,KeyError,TypeError,OSError) as exc:
        p.error(str(exc))
    print(json.dumps(r,indent=2,allow_nan=False))

if __name__=="__main__":
    main()
