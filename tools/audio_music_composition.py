"""Preserve native composition metadata without assuming runtime playback."""
from collections import Counter, defaultdict
import json
if __package__:
    from .audio_gain_parameters import ACCUMULATION, SCALING
else:
    from audio_gain_parameters import ACCUMULATION, SCALING


def build(primary, nested, graph, rows):
    local = defaultdict(list)
    for o in graph["objects"]:
        local[o["bank_key"],o["object_id"]].append(o)
    by_id=defaultdict(list)
    for o in graph["objects"]:
        by_id[o["object_id"]].append(o)
    banks = {1:primary}
    for b in graph["banks"]:
        if b["origin"] != "package_bank":
            continue
        matches = [n for n in nested["banks"] if n["package"]==b["package"]
                   and n["language_id"]==b["language_id"]
                   and n["package_bank_id"]==b["package_bank_id"]
                   and n["offset"]==b["package_offset"] and n.get("hirc_status")=="indexed"
                   and n.get("bank_id_matches_package") and n["status"]=="indexed"]
        if len(matches)!=1:
            raise ValueError("composition bank scope mismatch")
        banks[b["bank_key"]]=matches[0]["hirc"]
    tables={k:[] for k in ("tracks","sources","clips","segments","children","markers",
                            "stingers","containers","nodes","rules","automation","automation_points","state_properties","state_groups","state_entries","rtpc_curves","rtpc_points","parameter_refs","state_instances","bus_parameters","bus_chains","bus_ducking")}
    diagnostics=Counter()
    primary_media={int(r["media_id"]):r for r in rows}
    def object_key(bank,oid,types):
        candidates=local[bank,oid]
        if len(candidates)==1 and candidates[0]["object_type"] in types:
            return candidates[0]["object_key"]
        diagnostics["ambiguous_or_missing_object"]+=1
        return None
    def add(table,key,record,**extra):
        tables[table].append(dict(object_key=key,ordinal=len(tables[table]),**record,**extra))
    bus_nodes={}
    for bid,h in sorted(banks.items()):
        for s in h.get("states",[]):
            key=object_key(bid,s["state_instance_id"],{1})
            if key is not None:
                add("state_instances",key,s)
        for b in h.get("buses",[]):
            key=object_key(bid,b["bus_id"],{8,18})
            if key is not None:
                add("bus_parameters",key,b)
                bus_nodes[key]=(bid,b)
                for i,d in enumerate(b.get("ducking",[])):
                    candidates=local[bid,d["bus_id"]]
                    target=candidates[0]["object_key"] if len(candidates)==1 and candidates[0]["object_type"] in (8,18) else None
                    add("bus_ducking",key,d,duck_index=i,target_object_key=target,
                        resolution="local_candidate" if target is not None else "unresolved",
                        effective_gain_calculated=False)
        for t in h.get("music_tracks",[]):
            key=object_key(bid,t["track_id"],{11})
            if key is None:
                continue
            add("tracks",key,{k:v for k,v in t.items() if k not in ("sources","clips","automation")})
            node=t.get("parameter_node",{})
            for name in ("state_properties","state_groups","rtpc_curves"):
                for i,record in enumerate(node.get(name,[])):
                    entry={k:v for k,v in record.items() if k not in ("states","points")}
                    if "accumulation_raw" in entry:
                        entry["accumulation_name"]=ACCUMULATION.get(entry["accumulation_raw"])
                    if "scaling_raw" in entry:
                        entry["scaling_name"]=SCALING.get(entry["scaling_raw"])
                    add(name,key,entry,record_index=i)
                    for j,state in enumerate(record.get("states",[])):
                        sid=state["state_instance_id"]
                        same=local[bid,sid] if sid else []
                        pool=same or (by_id[sid] if sid else [])
                        target=pool[0]["object_key"] if len(pool)==1 and pool[0]["object_type"]==1 else None
                        add("state_entries",key,state,group_index=i,state_index=j,
                            target_object_key=target,resolution="local_candidate" if same and target is not None
                            else "cross_bank_candidate" if target is not None else "unresolved")
                    for j,point in enumerate(record.get("points",[])):
                        add("rtpc_points",key,point,curve_index=i,point_index=j)
            for field,types in (("direct_parent_id",{5,6,7,9,10,12,13}),("override_bus_id",{8,18})):
                if field not in node:
                    continue
                native=node[field]
                same=local[bid,native] if native else []
                pool=same or (by_id[native] if native else [])
                target=pool[0]["object_key"] if len(pool)==1 and pool[0]["object_type"] in types else None
                status=("no_explicit_reference" if not native else
                        "local_candidate" if same and target is not None else
                        "cross_bank_candidate" if target is not None else
                        "ambiguous_or_wrong_type" if pool else "external_or_missing")
                add("parameter_refs",key,dict(relation=field,native_id=native,target_object_key=target,
                    target_candidates=[o["object_key"] for o in pool],resolution=status,
                    node_status=node.get("status"),effective_gain_calculated=False))
            sources=defaultdict(list)
            for i,s in enumerate(t.get("sources",[])):
                add("sources",key,s,source_index=i)
                sources[s["source_id"]].append(i)
            for i,c in enumerate(t.get("clips",[])):
                matches=sources[c["source_id"]]
                source_index=matches[0] if c["source_id"] and len(matches)==1 else None
                event_key=object_key(bid,c["event_id"],{4}) if c.get("event_id") else None
                status=("unique_source" if source_index is not None else
                        "event_only" if not c["source_id"] and c.get("event_id") else "unresolved")
                payload_status="not_associated"
                payload_sha256=None
                if bid==1 and source_index is not None:
                    source=t["sources"][source_index]
                    r=primary_media.get(source["media_id"])
                    if r:
                        payload_status=r["status"]
                        payload_sha256=r.get("media_sha256")
                add("clips",key,c,clip_index=i,source_index=source_index,event_object_key=event_key,
                    association_status=status,payload_status=payload_status,payload_sha256=payload_sha256)
            for a in t.get("automation",[]):
                add("automation",key,{k:v for k,v in a.items() if k!="points"})
                for i,p in enumerate(a["points"]):
                    add("automation_points",key,p,automation_index=a["automation_index"],
                        clip_index=a["clip_index"],point_index=i)
        for s in h.get("music_segments",[]):
            key=object_key(bid,s["segment_id"],{10})
            if key is None:
                continue
            add("segments",key,{k:v for k,v in s.items() if k not in ("children","markers","stingers")})
            for i,child in enumerate(s.get("children",[])):
                target=object_key(bid,child,{11})
                add("children",key,dict(track_id=child),child_index=i,target_object_key=target)
            for i,m in enumerate(s.get("markers",[])):
                add("markers",key,m,marker_index=i)
            for i,m in enumerate(s.get("stingers",[])):
                add("stingers",key,m,stinger_index=i)
        for field,kind,types in (("music_playlists","playlist",{13}),("music_switches","switch",{12})):
            for c in h.get(field,[]):
                key=object_key(bid,c["container_id"],types)
                if key is None:
                    continue
                add("containers",key,{k:v for k,v in c.items() if k!="nodes"},container_kind=kind)
                for i,n in enumerate(c.get("nodes",[])):
                    add("nodes",key,n,container_kind=kind,node_index=i)
        for t in h.get("music_transitions",[]):
            key=object_key(bid,t["container_id"],{12,13})
            if key is None:
                continue
            for i,r in enumerate(t.get("rules",[])):
                add("rules",key,r,rule_index=i,parser_status=t["status"],
                    rule_offset=t.get("rule_offset"))
    # Trace bus routing only; stop at ambiguity, missing nodes or cycles. Never apply gain.
    for key,(bid,b) in sorted(bus_nodes.items()):
        chain,seen=[],set()
        current=key
        status="unresolved"
        while current not in seen:
            seen.add(current)
            chain.append(current)
            scope,node=bus_nodes[current]
            if node["status"]!="property_prefix_parsed":
                status="unparsed_bus"
                break
            parent=node["override_bus_id"]
            if not parent:
                status="root_candidate"
                break
            same=local[scope,parent]
            if len(same)!=1 or same[0]["object_key"] not in bus_nodes:
                status="ambiguous_or_external_bus"
                break
            current=same[0]["object_key"]
        else:
            status="cycle"
        add("bus_chains",key,dict(chain_object_keys=chain,status=status,effective_gain_calculated=False))
    return dict(**tables,counts={k:len(v) for k,v in tables.items()},
                diagnostics=dict(diagnostics),timeline_unit="milliseconds_native",
                playback_simulated=False,rendered=False)


def write_composition(db, composition):
    """Link every row to its bank-scoped event object; preserve raw parser evidence."""
    for name in ("tracks","sources","clips","segments","children","markers","stingers",
                 "containers","nodes","rules","automation","automation_points","state_properties","state_groups","state_entries","rtpc_curves","rtpc_points","parameter_refs","state_instances","bus_parameters","bus_chains","bus_ducking"):
        table="composition_"+name
        db.execute(f"""CREATE TABLE {table}(ordinal INTEGER PRIMARY KEY,
                   object_key INTEGER NOT NULL REFERENCES event_object,
                   record_json TEXT NOT NULL)""")
        db.executemany(f"INSERT INTO {table} VALUES (?,?,?)",
                       [(r["ordinal"],r["object_key"],json.dumps(r,sort_keys=True,allow_nan=False))
                        for r in composition[name]])
        db.execute(f"CREATE INDEX ix_{table}_object ON {table}(object_key)")
    # Native numeric columns are exposed for timelines without interpreting trim/loop semantics.
    db.execute("""CREATE VIEW composition_clip_timeline AS SELECT object_key, ordinal,
        json_extract(record_json,'$.subtrack_id') AS subtrack_id,
        json_extract(record_json,'$.source_id') AS source_id,
        json_extract(record_json,'$.play_at_ms') AS play_at_ms,
        json_extract(record_json,'$.begin_trim_ms') AS begin_trim_ms,
        json_extract(record_json,'$.end_trim_ms') AS end_trim_ms,
        json_extract(record_json,'$.source_duration_ms') AS source_duration_ms,
        json_extract(record_json,'$.association_status') AS association_status
        FROM composition_clips""")
