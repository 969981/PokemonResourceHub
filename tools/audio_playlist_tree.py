"""Bounded reference traversal of bank-scoped MusicPlaylist suffix candidates."""
from collections import defaultdict
if __package__:
    from .audio_playlist_preview import concatenate
else:
    from audio_playlist_preview import concatenate

MODES={0:"ContinuousSequence",1:"StepSequence",2:"ContinuousRandom",3:"StepRandom"}

def playback_order(report,container_key,*,loop_overrides=None,choices=None,limit=256):
    if type(limit) is not int or not 1<=limit<=4096:
        raise ValueError("invalid sequence limit")
    loop_overrides=loop_overrides or {}
    choices=choices or {}
    c=report["music_composition"]
    objects=report["music_event_graph"]["objects"]
    owners=[o for o in objects if o["object_key"]==container_key and o["object_type"]==13]
    containers=[r for r in c["containers"] if r["object_key"]==container_key and r["container_kind"]=="playlist"]
    if len(owners)!=1 or len(containers)!=1 or containers[0]["status"]!="unique_suffix_candidate":
        raise ValueError("unresolved playlist")
    bank=owners[0]["bank_key"]
    nodes=sorted((r for r in c["nodes"] if r["object_key"]==container_key and r["container_kind"]=="playlist"),key=lambda r:r["node_index"])
    if not 1<=len(nodes)<=4096 or [n["node_index"] for n in nodes]!=list(range(len(nodes))):
        raise ValueError("invalid playlist node indices")
    children=defaultdict(list)
    stack=[]
    leaf_targets={}
    for i,n in enumerate(nodes):
        while stack and len(children[stack[-1]])==nodes[stack[-1]]["child_count"]:
            stack.pop()
        parent=stack[-1] if stack else -1
        if n["parent_index"]!=parent or (i and parent==-1):
            raise ValueError("invalid preorder parent")
        count=n["child_count"]
        if type(count) is not int or not 0<=count<=len(nodes)-i-1:
            raise ValueError("invalid child count")
        children[parent].append(i)
        if count:
            if n["segment_id"] or n["mode_raw"] not in MODES:
                raise ValueError("unsupported playlist group")
            stack.append(i)
            if len(stack)>128:
                raise ValueError("playlist nesting limit")
        else:
            matches=[o for o in objects if o["bank_key"]==bank and o["object_id"]==n["segment_id"]]
            if len(matches)!=1 or matches[0]["object_type"]!=10 or not n["segment_id"]:
                raise ValueError("unresolved local segment")
            leaf_targets[i]=matches[0]["object_key"]
    if any(len(children[i])!=n["child_count"] for i,n in enumerate(nodes)):
        raise ValueError("incomplete playlist tree")
    if not set(loop_overrides)<=set(range(len(nodes))) or not set(choices)<=set(range(len(nodes))):
        raise ValueError("unknown context node")
    result=[]; visits=defaultdict(int); used_loops=set(); used_choices=set(); operations=0
    def walk(i):
        nonlocal operations
        n=nodes[i]
        count=n["loop"]
        if i in loop_overrides:
            count=loop_overrides[i]; used_loops.add(i)
        elif count<=0 or n.get("loop_min",0) or n.get("loop_max",0):
            raise ValueError("explicit finite loop override required")
        if type(count) is not int or not 1<=count<=limit:
            raise ValueError("invalid finite loop count")
        for _ in range(count):
            operations+=1
            if operations>limit*128 or len(result)>=limit:
                raise ValueError("playlist expansion limit")
            visit=visits[i]; visits[i]+=1
            if i in leaf_targets:
                result.append(dict(segment_object_key=leaf_targets[i],segment_id=n["segment_id"],node_index=i,visit=visit))
                continue
            mode=n["mode_raw"]
            cs=children[i]
            if mode==0:
                selected=cs
            else:
                if i not in choices or visit>=len(choices[i]):
                    raise ValueError("explicit step/random child selection required")
                used_choices.add(i)
                choice=choices[i][visit]
                if not isinstance(choice,list) or not choice or any(type(k) is not int or k not in cs for k in choice):
                    raise ValueError("invalid child selection")
                if mode in (1,3) and len(choice)!=1:
                    raise ValueError("step mode requires one child")
                if mode==2 and (len(choice)!=len(cs) or set(choice)!=set(cs)):
                    raise ValueError("continuous random preview requires child permutation")
                selected=choice
            for child in selected:
                walk(child)
    walk(0)
    if used_loops!=set(loop_overrides) or used_choices!=set(choices) or any(visits[i]!=len(choices[i]) for i in used_choices):
        raise ValueError("unused playlist context")
    return dict(container_object_key=container_key,order=result,policy="bounded_reference_tree",
                native_rng_verified=False,native_transitions_applied=False,original_playback_verified=False)


def build_playlist(report,container_key,plans,*,loop_overrides=None,choices=None,limit=256,cue_only=True,loop_segments=None):
    order=playback_order(report,container_key,loop_overrides=loop_overrides,choices=choices,limit=limit)
    selected=[]
    for row in order["order"]:
        key=row["segment_object_key"]
        if key not in plans or plans[key].get("reference_evidence",{}).get("segment_object_key")!=key:
            raise ValueError("missing or mismatched segment plan")
        selected.append(plans[key])
    p=concatenate(selected,cue_only=cue_only,loop_segments=loop_segments)
    p["reference_evidence"]["playlist_tree"]=order
    return p


def main():
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit",type=Path)
    p.add_argument("context",type=Path)
    p.add_argument("--container-key",required=True,type=int)
    p.add_argument("--limit",type=int,default=256)
    p.add_argument("--accept-reference",action="store_true")
    a=p.parse_args()
    if not a.accept_reference:
        p.error("explicit reference opt-in required")
    try:
        report=json.loads(a.audit.read_text(encoding="utf-8"))
        ctx=json.loads(a.context.read_text(encoding="utf-8"))
        plans={int(k):json.loads(Path(v).read_text(encoding="utf-8")) for k,v in ctx["plans"].items()}
        result=build_playlist(report,a.container_key,plans,
                              loop_overrides={int(k):v for k,v in ctx.get("loop_overrides",{}).items()},
                              choices={int(k):v for k,v in ctx.get("choices",{}).items()},
                              limit=a.limit,loop_segments=ctx.get("loop_segments"))
    except (ValueError,KeyError,TypeError,OSError) as exc:
        p.error(str(exc))
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
