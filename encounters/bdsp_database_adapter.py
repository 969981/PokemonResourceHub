"""Integrate pinned BDSP native tables without assigning unverified game semantics."""
from bdsp_underground_native import decode_bundle

def import_tables(db, sid, doc, insert, j):
    for t in doc["tables"]:
        o=t["object"]
        aid=insert(db,"bdsp_ug_asset",source_id=sid,name=t["name"],path=t["path"],path_id=t["path_id"],
                   kind=t["kind"],object_offset=o["offset"],object_bytes=o["size"],type_index=o["type_index"],
                   metadata_json=j({k:v for k,v in t.items() if k!="rows"}))
        for i,r in enumerate(t["rows"]):
            insert(db,"bdsp_ug_row",asset_id=aid,source_index=i,
                   species_raw=r.get("monsno"),version_raw=r.get("version"),zukanflag_raw=r.get("zukanflag"),
                   zone_raw=r.get("ZoneID"),group_raw=r.get("id"),target_name=r.get("FileName"),
                   level_min=r.get("MinLv"),level_max=r.get("MaxLv"),properties_json=j(r))

def add_bdsp(db,root,manifest,source,insert,j,safe_read):
    meta,=[r for r in manifest["payload_index"] if r["game"]=="BDSP" and r["path"].endswith("/UnderGround/data/ugdata")]
    raw=safe_read(root,meta["path"])
    sid=source(db,meta,raw,"native","shared")
    doc=decode_bundle(raw)
    import_tables(db,sid,doc,insert,j)
    expected={"bdsp_ug_asset":17,"bdsp_ug_region_species":491,"bdsp_ug_randmark_region":20,"bdsp_ug_position_vector":1500}
    for table,count in expected.items():
        if db.execute(f"SELECT count(*) FROM {table} WHERE source_id=?",(sid,)).fetchone()[0]!=count:
            raise ValueError("BDSP native relation mismatch: "+table)
    # Explicit source-only receipt, not proof of PKL generation or game runtime.
    if db.execute("SELECT count(*) FROM reference_encounter_index WHERE source_id=?",(sid,)).fetchone()[0]:
        raise ValueError("native data leaked into reference index")
