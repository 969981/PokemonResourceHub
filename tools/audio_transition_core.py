"""Reference transition rule candidates and musical synchronization arithmetic.

No native precedence, automatic transition playback or game-runtime equivalence.
"""
from fractions import Fraction
from math import isfinite

ANY=0xffffffff
SYNC={0:"Immediate",1:"NextGrid",2:"NextBar",3:"NextBeat",4:"NextMarker",
      5:"NextUserMarker",6:"EntryMarker",7:"ExitMarker",8:"ExitNever",9:"LastExitPosition"}
ENTRY={0:"EntryMarker",1:"SameTime",2:"RandomMarker",3:"RandomUserMarker",4:"LastExitTime"}
STATUSES={"unique_rule_suffix_candidate","anchored_rule_suffix_candidate"}


def native_id(value):
    if type(value) is not int or not 0<=value<=ANY:
        raise ValueError("invalid native object ID")
    return value


def matching_rules(report,container_key,source_id,destination_id):
    """Match exact IDs and ANY; ID zero represents an absent object, not a wildcard."""
    native_id(source_id); native_id(destination_id)
    if ANY in (source_id,destination_id):
        raise ValueError("wildcard is not a concrete object ID")
    c=report["music_composition"]
    objects=report["music_event_graph"]["objects"]
    owners=[o for o in objects if o["object_key"]==container_key and o["object_type"] in (12,13)]
    if len(owners)!=1:
        raise ValueError("unresolved transition container")
    bank=owners[0]["bank_key"]
    for oid in (source_id,destination_id):
        if oid:
            pool=[o for o in objects if o["bank_key"]==bank and o["object_id"]==oid]
            if len(pool)!=1 or pool[0]["object_type"] not in (10,12,13):
                raise ValueError("unresolved local music object")
    rows=[r for r in c["rules"] if r["object_key"]==container_key]
    if not rows or any(r["parser_status"] not in STATUSES for r in rows):
        raise ValueError("unresolved transition rule inventory")
    if sorted(r["rule_index"] for r in rows)!=list(range(len(rows))):
        raise ValueError("ambiguous rule inventory")
    matches=[]
    for r in sorted(rows,key=lambda r:r["rule_index"]):
        src,dst=r["source_ids"],r["destination_ids"]
        if not src or not dst:
            raise ValueError("empty transition ID set")
        for value in src+dst:
            native_id(value)
        def matches_id(ids,oid):
            return oid in ids or (oid!=0 and ANY in ids)
        if matches_id(src,source_id) and matches_id(dst,destination_id):
            matches.append(dict(rule_index=r["rule_index"],source_exact=source_id in src,
                                destination_exact=destination_id in dst,rule=r))
    return dict(container_object_key=container_key,source_id=source_id,destination_id=destination_id,
                candidates=matches,status="unique_candidate" if len(matches)==1 else
                "ambiguous" if matches else "no_match",native_precedence_verified=False)


def choose_rule(result,rule_index=None):
    matches=result["candidates"]
    if rule_index is None:
        if len(matches)!=1:
            raise ValueError("explicit rule selection required")
        return matches[0]["rule"]
    selected=[r["rule"] for r in matches if r["rule_index"]==rule_index]
    if len(selected)!=1:
        raise ValueError("selected rule does not match")
    return selected[0]


def rational(v):
    if not isfinite(v):
        raise ValueError("nonfinite timing")
    return Fraction(str(v))


def synchronization(segment,sync_type,request_ms,*,strict_next=True):
    """Reference positions relative to segment entry; exact rational arithmetic."""
    request=rational(request_ms)
    entry=rational(segment["entry_ms"])
    exit=rational(segment["exit_ms"])
    if not 0<=entry<exit or not entry<=request<=exit:
        raise ValueError("request outside segment cue range")
    if sync_type==0:
        point=request
    elif sync_type==7:
        point=exit
    elif sync_type in (1,2,3):
        if sync_type==1:
            period=rational(segment["grid_period_ms"])
            origin=entry+rational(segment["grid_offset_ms"])
        else:
            tempo=rational(segment["tempo_bpm"])
            if tempo<=0:
                raise ValueError("invalid tempo")
            beat=segment["beat_value"]
            beats=segment["beats_per_bar"]
            if type(beat) is not int or beat not in (1,2,4,8,16,32) or type(beats) is not int or not 1<=beats<=32:
                raise ValueError("invalid time signature")
            period=Fraction(60000)*4/(tempo*beat)
            if sync_type==2:
                period*=beats
            origin=entry
        if period<=0:
            raise ValueError("invalid sync period")
        q=(request-origin)/period
        step=q.numerator//q.denominator
        if strict_next or q.denominator!=1:
            step+=1
        point=origin+step*period
    else:
        raise ValueError("synchronization requires additional runtime context")
    if not request<=point<=exit:
        raise ValueError("no eligible synchronization before exit")
    return dict(sync_type=SYNC[sync_type],position_ms=float(point),
                position_fraction=[point.numerator,point.denominator],
                strict_next=bool(strict_next),native_timing_verified=False)


def transition_evidence(report,container_key,source_id,destination_id,rule_index=None):
    result=matching_rules(report,container_key,source_id,destination_id)
    r=choose_rule(result,rule_index)
    src,dst=r["source"],r["destination"]
    if src["sync_type"] not in SYNC or dst["entry_type"] not in ENTRY:
        raise ValueError("unsupported transition enum")
    target=None
    t=r.get("transition_object")
    if t and t["segment_id"]:
        objects=report["music_event_graph"]["objects"]
        owner=next(o for o in objects if o["object_key"]==container_key)
        pool=[o for o in objects if o["bank_key"]==owner["bank_key"] and o["object_id"]==t["segment_id"]]
        if len(pool)!=1 or pool[0]["object_type"]!=10:
            raise ValueError("unresolved transition segment")
        target=pool[0]["object_key"]
    return dict(rule_index=r["rule_index"],source_sync=SYNC[src["sync_type"]],
                destination_entry=ENTRY[dst["entry_type"]],source_fade=src,
                destination_fade=dst,transition_object=t,transition_segment_object_key=target,
                native_precedence_verified=False,native_transitions_applied=False)


def describe_transition(report,container_key,source_id,destination_id,request_ms,rule_index=None):
    """Calculate source synchronization and retain native fade fields without guessing offsets."""
    result=transition_evidence(report,container_key,source_id,destination_id,rule_index)
    objects=report["music_event_graph"]["objects"]
    owner=next(o for o in objects if o["object_key"]==container_key)
    pool=[o for o in objects if o["bank_key"]==owner["bank_key"] and o["object_id"]==source_id]
    if len(pool)!=1 or pool[0]["object_type"]!=10:
        raise ValueError("source must be a resolved music segment")
    segments=[s for s in report["music_composition"]["segments"] if s["object_key"]==pool[0]["object_key"]]
    if len(segments)!=1 or segments[0]["status"]!="unique_suffix_candidate":
        raise ValueError("unresolved source timing")
    if result["source_fade"]["cue_filter"]:
        raise ValueError("source cue filtering requires runtime context")
    result["synchronization"]=synchronization(segments[0],result["source_fade"]["sync_type"],request_ms)
    result["fade_offsets_applied"]=False
    return result


def main():
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit",type=Path)
    p.add_argument("--container-key",type=int,required=True)
    p.add_argument("--source-id",type=int,required=True)
    p.add_argument("--destination-id",type=int,required=True)
    p.add_argument("--rule-index",type=int)
    p.add_argument("--request-ms",type=float)
    a=p.parse_args()
    try:
        report=json.loads(a.audit.read_text(encoding="utf-8"))
        if a.request_ms is not None:
            result=describe_transition(report,a.container_key,a.source_id,a.destination_id,a.request_ms,a.rule_index)
        elif a.rule_index is not None:
            result=transition_evidence(report,a.container_key,a.source_id,a.destination_id,a.rule_index)
        else:
            result=matching_rules(report,a.container_key,a.source_id,a.destination_id)
    except (OSError,KeyError,ValueError,TypeError) as exc:
        p.error(str(exc))
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
