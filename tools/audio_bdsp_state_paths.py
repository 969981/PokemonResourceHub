"""BDSP pinned local state-path candidate audit. No source downloads or audio publishing."""
import argparse
import json
import struct
from collections import Counter, defaultdict
from pathlib import Path
if __package__:
    from .wwise_audio_index import chunks, hirc_index
    from .convert_bgm_allowlist import git_blob_sha1
else:
    from wwise_audio_index import chunks, hirc_index
    from convert_bgm_allowlist import git_blob_sha1

ROOT=Path(__file__).resolve().parents[1]

def state_groups(data):
    parts=chunks(data)
    version,=struct.unpack_from("<I",parts[b"BKHD"])
    if version!=135:
        raise ValueError("expected Wwise 135")
    b=parts[b"STMG"]
    if len(b)<12:
        raise ValueError("short STMG")
    count,=struct.unpack_from("<I",b,8)
    pos=12
    if count>(len(b)-pos)//12:
        raise ValueError("invalid state group count")
    groups=[]
    for _ in range(count):
        if pos+12>len(b):
            raise ValueError("short state group")
        gid,default,n=struct.unpack_from("<III",b,pos)
        pos+=12
        if n>(len(b)-pos)//12:
            raise ValueError("invalid state transition count")
        rules=[]
        for _ in range(n):
            src,dst,ms=struct.unpack_from("<III",b,pos)
            pos+=12
            rules.append(dict(from_id=src,to_id=dst,time_ms=ms))
        groups.append(dict(group_id=gid,default_transition_ms=default,transitions=rules))
    if len({g["group_id"] for g in groups})!=len(groups):
        raise ValueError("duplicate group")
    return dict(groups=groups,consumed_bytes=pos,chunk_bytes=len(b))

def leaf_paths(tree):
    """Enumerate explicit encoded paths; no default/weight/priority simulation."""
    if tree.get("status")!="unique_suffix_candidate":
        return []
    groups=tree["groups"]
    nodes={n["index"]:n for n in tree["nodes"]}
    if len(nodes)!=len(tree["nodes"]):
        raise ValueError("duplicate tree node")
    paths=[]
    for n in nodes.values():
        if "target_id" not in n:
            continue
        path=[]
        cur=n
        visited=set()
        while cur["index"]!=0:
            i=cur["index"]
            level=cur["level"]
            if i in visited or not 1<=level<=len(groups):
                raise ValueError("invalid tree parent chain")
            visited.add(i)
            arg=groups[level-1]
            path.append(dict(group_id=arg["group_id"],group_type=arg["group_type"],
                             value_id=cur["key"],wildcard_candidate=cur["key"]==0))
            cur=nodes[cur["parent_index"]]
            if cur["level"]!=level-1:
                raise ValueError("invalid parent level")
        paths.append(dict(node_index=n["index"],target_id=n["target_id"],
                          target_status=n["status"],conditions=list(reversed(path))))
    return paths

def state_candidates(index,names):
    """Only unique bank-local objects. Nested switch choices remain unconstrained."""
    known={(g["group_id"],s["id"]):(g["name"],s["name"])
           for g in names["music_state_groups"] for s in g["states"]}
    modes={(g["group_id"],s["id"]):(g["name"],s["name"])
           for g in names.get("music_mode_groups",[]) for s in g["states"]}
    kinds=defaultdict(list)
    for o in index["objects"]:
        kinds[o["id"]].append(o["type"])
    outgoing=defaultdict(list)
    for e in index.get("music_graph",{}).get("edges",[]):
        if len(kinds[e["source_id"]])==1:
            outgoing[e["source_id"]].append(e)
    # Reach switch containers only through named BGM play events, not arbitrary SFX.
    root_events={r["id"] for r in names["music_events"] if r["name"].startswith("PLAY_")
                 and kinds[r["id"]]==[4]}
    allowed={"event_action","play_target","switch_target","playlist_segment","segment_track"}
    def walk(roots, relations):
        stack=list(roots)
        seen=set()
        media=set()
        unresolved=set()
        while stack:
            oid=stack.pop()
            if oid in seen:
                continue
            seen.add(oid)
            for edge in outgoing[oid]:
                relation=edge["relation"]
                if relation in ("track_media","sound_media") and edge["target_domain"]=="media":
                    media.add(edge["target_id"])
                elif relation in relations and edge["target_domain"]=="object":
                    target=edge["target_id"]
                    if edge["status"]=="local" and len(kinds[target])==1:
                        stack.append(target)
                    else:
                        unresolved.add((oid,target,relation))
        return seen,media,unresolved
    reachable,_,_=walk(root_events,allowed)
    result=[]
    for tree in index.get("music_switches",[]):
        cid=tree["container_id"]
        if cid not in reachable or kinds[cid]!=[12]:
            continue
        for leaf in leaf_paths(tree):
            conditions=leaf["conditions"]
            matched=[known[c["group_id"],c["value_id"]] for c in conditions
                     if c["group_type"]==1 and (c["group_id"],c["value_id"]) in known]
            mode_matches=[modes[c["group_id"],c["value_id"]] for c in conditions
                          if c["group_type"]==1 and (c["group_id"],c["value_id"]) in modes]
            if not matched and not mode_matches:
                continue
            if leaf["target_status"]!="local_music_object" or len(kinds[leaf["target_id"]])!=1:
                seen,media,missing=set(),set(),{(cid,leaf["target_id"],"switch_target")}
            else:
                seen,media,missing=walk([leaf["target_id"]],allowed)
            result.append(dict(container_id=cid,**leaf,
                               named_states=[dict(group=g,state=s) for g,s in matched],
                               named_modes=[dict(group=g,state=s) for g,s in mode_matches],
                               possible_media_ids=sorted(media),
                               unresolved_edges=[list(x) for x in sorted(missing)],
                               nested_switch_unconstrained=any(kinds[x]==[12] for x in seen),
                               evidence="explicit_state_path_candidate"))
    matched_states={(s["group"],s["state"]) for r in result for s in r["named_states"]}
    coverage=[dict(group=g["name"],expected=len(g["states"]),
                   matched=sum((g["name"],s["name"]) in matched_states for s in g["states"]),
                   unmatched=[s["name"] for s in g["states"] if (g["name"],s["name"]) not in matched_states])
              for g in names["music_state_groups"]]
    mode_paths=[r for r in result if r["named_modes"]]
    return dict(named_play_events=sorted(root_events),paths=result,
                state_coverage=coverage,mode_path_count=len(mode_paths),
                mode_conditions_matched=sorted({s["state"] for r in mode_paths for s in r["named_modes"]}),
                state_names_matched=len({(s["group"],s["state"]) for r in result for s in r["named_states"]}),
                media_ids=sorted({m for r in result for m in r["possible_media_ids"]}),
                playback_simulated=False)

def media_inventory_matches(media_ids, inventory):
    """Directory metadata match only; never equate a candidate with verified playable media."""
    by_id=defaultdict(list)
    for row in inventory["entries"]:
        by_id[int(row["media_id"])].append(row)
    matches=[]
    for mid in sorted(set(media_ids)):
        rows=by_id[mid]
        matches.append(dict(media_id=mid,status="loose_inventory_match" if len(rows)==1 else
                            "ambiguous" if rows else "missing_loose_or_embedded",
                            candidates=rows))
    return matches

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    root=args.input.resolve()
    out=args.out.resolve()
    if root==out or root in out.parents or out in root.parents:
        p.error("input and output must be separate")
    names=json.loads((ROOT/"catalog/audio_bdsp_name_audit.json").read_text(encoding="utf-8"))
    init,main=root/"Init.bnk",root/"Delphis_Main.bnk"
    for path,blob in ((init,names["init_bank"]["git_blob"]),(main,names["main_bank"]["git_blob"])):
        if not path.is_file() or git_blob_sha1(path)!=blob:
            p.error("missing or mismatched pinned bank: "+path.name)
    groups=state_groups(init.read_bytes())
    index=hirc_index(main.read_bytes())
    result=state_candidates(index,names)
    inventory=json.loads((ROOT/"catalog/audio_bdsp_loose_inventory.json").read_text(encoding="utf-8"))
    if inventory["revision"]!=names["revision"] or inventory["repository"]!=names["repository"]:
        p.error("inventory source scope mismatch")
    result["media_inventory_matches"]=media_inventory_matches(result["media_ids"],inventory)
    result["media_inventory_counts"]=dict(Counter(r["status"] for r in result["media_inventory_matches"]))
    out.mkdir(parents=True,exist_ok=True)
    (out/"bdsp_music_state_candidates.json").write_text(json.dumps(dict(schema_version=1,
        revision=names["revision"],main_blob=names["main_bank"]["git_blob"],global_states=groups,
        **result),indent=2)+"\n",encoding="utf-8")
    print(json.dumps(dict(paths=len(result["paths"]),states=result["state_names_matched"],
                          media_candidates=len(result["media_ids"])),sort_keys=True))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
