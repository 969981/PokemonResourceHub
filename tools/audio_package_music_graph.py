"""Bank-scoped event graph for package audits; never drives conversion."""
from collections import Counter, defaultdict
if __package__:
    from .music_graph_core import EXPECTED
    from .audio_name_evidence import wwise_id
else:
    from music_graph_core import EXPECTED
    from audio_name_evidence import wwise_id


def build(primary, nested, rows, source, name_audit=None):
    banks, objects, edges, reach, names = [], [], [], [], []
    local, global_ids, outgoing = defaultdict(list), defaultdict(list), defaultdict(list)
    indexed = []
    def add_bank(h, origin, **extra):
        key = len(banks)+1
        banks.append(dict(bank_key=key, bank_id=h["bank_id"], bank_version=h["bank_version"],
                          origin=origin, **extra))
        indexed.append((key,h))
        for o in h["objects"]:
            obj = dict(object_key=len(objects)+1, bank_key=key, object_id=o["id"],
                       object_type=o["type"], offset=o["offset"], size=o["size"])
            objects.append(obj)
            local[key,o["id"]].append(obj)
            global_ids[o["id"]].append(obj)
    add_bank(primary,"pinned_bgm_bank",bank_blob=source["bank"]["git_blob"])
    nested_by_key = {}
    for b in nested["banks"]:
        if b["status"]!="indexed" or b.get("hirc_status")!="indexed" or not b.get("bank_id_matches_package"):
            continue
        add_bank(b["hirc"],"package_bank",package=b["package"],language_id=b["language_id"],
                 package_bank_id=b["package_bank_id"],package_offset=b["offset"])
        nested_by_key[banks[-1]["bank_key"]] = b
    primary_media = {int(r["media_id"]):r for r in rows}
    for key,h in indexed:
        modes = defaultdict(set)
        for s in h.get("sound_sources",[]):
            if s["media_id"] is not None:
                modes[s["sound_id"],s["media_id"]].add(s["stream_type"])
        for t in h.get("music_tracks",[]):
            for s in t.get("sources",[]):
                modes[t["track_id"],s["media_id"]].add(s["stream_type"])
        nested_bank = nested_by_key.get(key)
        nested_ids = set(nested_bank["media_ids"]) if nested_bank else set()
        nested_media = {m["media_id"]:m for m in nested_bank["media"]} if nested_bank else {}
        for e in h.get("music_graph",{}).get("edges",[]):
            edge = dict(e,edge_key=len(edges)+1,bank_key=key,source_object_key=None,
                        target_object_key=None,target_candidates=[])
            src = local[key,e["source_id"]]
            if len(src)==1:
                edge["source_object_key"]=src[0]["object_key"]
            if e["target_domain"]=="media":
                mid=e["target_id"]
                mode=sorted(modes[e["source_id"],mid])
                edge["stream_types"]=mode
                if key==1:
                    r=primary_media.get(mid)
                    edge["resolution"]="primary_audit_candidate" if r else "payload_unverified"
                    if r:
                        edge["payload_status"]=r["status"]
                        edge["payload_sha256"]=r.get("media_sha256")
                elif mode==[0] and str(mid) in nested_ids:
                    edge["resolution"]="same_bank_embedded_inventory"
                    edge["payload_sha256"]=nested_media.get(str(mid),{}).get("media_sha256")
                else:
                    edge["resolution"]="nested_stream_or_payload_unverified"
                # Never inherit a primary selection just because a nested Media ID matches.
            else:
                same=local[key,e["target_id"]]
                pool=same or global_ids[e["target_id"]]
                edge["target_candidates"]=[o["object_key"] for o in pool]
                if len(pool)==1 and pool[0]["object_type"] in EXPECTED.get(e["relation"],set()):
                    edge["target_object_key"]=pool[0]["object_key"]
                    edge["resolution"]="local" if same else "cross_bank_candidate"
                else:
                    edge["resolution"]="ambiguous_or_wrong_type" if pool else "external_or_missing"
            edges.append(edge)
            if edge["source_object_key"] is not None:
                outgoing[edge["source_object_key"]].append(edge)
    # Only primary-bank events; keep candidate cross-bank paths separate from local paths.
    for o in objects:
        if o["bank_key"]!=1 or o["object_type"]!=4:
            continue
        pending=[(o["object_key"],False)]
        seen=set()
        targets={}
        while pending:
            node,cross=pending.pop()
            if (node,cross) in seen:
                continue
            seen.add((node,cross))
            for e in outgoing[node]:
                if e["target_domain"]=="media":
                    k=(e["bank_key"],e["target_id"])
                    targets.setdefault(k,set()).add("cross_bank_candidate" if cross else "local_reference")
                elif e["target_object_key"] is not None:
                    pending.append((e["target_object_key"],cross or e["resolution"]=="cross_bank_candidate"))
        for (bank,mid),evidence in sorted(targets.items()):
            reach.append(dict(event_object_key=o["object_key"],source_bank_key=bank,
                              media_id=str(mid),path_evidence=sorted(evidence)))
    if name_audit and source["game"]=="LA" and name_audit["revision"]==source["revision"] and name_audit["bank_blob"]==source["bank"]["git_blob"]:
        for n in name_audit["names"]:
            matches=local[1,n["event_id"]]
            if len(matches)==1 and matches[0]["object_type"]==4 and wwise_id(n["name"])==n["event_id"]:
                names.append(dict(event_object_key=matches[0]["object_key"],name=n["name"],
                                  source_blob=name_audit["source_blob"],byte_offset=n["byte_offset"],
                                  evidence="pinned_name_hash_match"))
    return dict(banks=banks,objects=objects,edges=edges,reachability=reach,event_names=names,
                resolution_counts=dict(Counter(e["resolution"] for e in edges)),
                playback_simulated=False)
