"""Decode original ZA spawner/transform/dimension relations, no runtime claims."""
from collections import Counter
from pathlib import Path
from modern_catalog_adapter import FB,rows_csv

def grouped(f):
    for g,group in enumerate(f.tables(f.root(),0)):
        for i,t in enumerate(f.tables(group,0)):
            yield g,i,t

def vector_count(f,t,i):
    return f.vec(t,i)[1]

def decode_spawners(raw):
    f=FB(raw)
    out=[]
    for g,i,t in grouped(f):
        appearances=[]
        for a in f.tables(t,1):
            c=f.obj(a,8)
            appearances.append(dict(name=f.string(a,0),scene=f.string(a,1),min=f.number(c,0) if c is not None else None,max=f.number(c,1) if c is not None else None,tag_count=vector_count(f,a,5)))
        targets=[]
        for x in f.tables(t,5):
            repop=f.obj(x,11)
            targets.append(dict(native_id=f.string(x,0),weight=f.number(x,1),max_count=f.number(x,2),additional_level=f.number(x,3),time_raw=f.number(x,6),weather_raw=f.number(x,7),condition_count=vector_count(f,x,9),ui_condition_count=vector_count(f,x,10),repop_after_captured=f.number(repop,0) if repop is not None else None,repop_after_defeated=f.number(repop,1) if repop is not None else None))
        c=f.obj(t,4)
        out.append(dict(group=g,index=i,native_id=f.string(t,0),condition_count=vector_count(f,t,2),ui_condition_count=vector_count(f,t,3),cooldown_condition=f.number(c,0) if c is not None else None,cooldown_time=f.number(c,1,"f32") if c is not None else None,appearances=appearances,targets=targets))
    return out

def decode_transforms(raw):
    f=FB(raw)
    def field_hex(t,i):
        p=f.field(t,i)
        if p is None:
            return None
        if p+12>len(f.data):
            raise ValueError("truncated transform")
        return bytes(f.data[p:p+12]).hex()
    return [dict(group=g,index=i,name=f.string(t,0),position_hex=field_hex(t,1),rotation_hex=field_hex(t,2),attach_enabled=int(bool(f.number(t,3,"u8")))) for g,i,t in grouped(f)]

def decode_dimensions(raw):
    f=FB(raw)
    out=[]
    for g,i,t in grouped(f):
        for ri,r in enumerate(f.tables(t,1)):
            for pi,p in enumerate(f.tables(r,1)):
                for ti,x in enumerate(f.tables(p,2)):
                    out.append(dict(group=g,index=i,rank_index=ri,pattern_index=pi,target_index=ti,dimension_type=f.number(t,0),rank_raw=f.number(r,0),pattern_raw=f.number(p,0),pattern_weight=f.number(p,1),weight=f.number(x,1),spawner_native_id=f.string(x,0)))
    return out

def dim_signature(r):
    return (r["spawner_native_id"],r["dimension_type"],r["rank_raw"],r["pattern_raw"],r["pattern_weight"],r["weight"])

def check_dimensions(rows,reference):
    expected=Counter((r["spawner"],*(int(r[k]) for k in ("type","rank","pattern","pattern_weight","weight"))) for r in reference)
    if Counter(map(dim_signature,rows))!=expected:
        raise ValueError("dimension reference multiset mismatch")

def check_spawners(rows,reference,edges):
    actual=Counter((r["group"],r["index"],r["native_id"],len(r["targets"]),r["condition_count"],r["ui_condition_count"]) for r in rows)
    expected=Counter((int(r["db"]),int(r["row"]),r["id"],int(r["target_count"]),int(r["spawner_conditions"]),int(r["spawner_ui_conditions"])) for r in reference)
    if actual!=expected:
        raise ValueError("spawner reference mismatch")
    actual=Counter((r["native_id"],x["native_id"],x["weight"],x["additional_level"],x["time_raw"],x["weather_raw"],x["condition_count"],r["condition_count"]) for r in rows for x in r["targets"])
    expected=Counter((r["spawner_id"],r["encounter_id"],*(int(r[k]) for k in ("weight","additional_level","time","weather","target_conditions","spawner_conditions"))) for r in edges)
    if actual!=expected:
        raise ValueError("target reference multiset mismatch")

def add_relationships(db,root,manifest,source,insert,j,safe_read):
    def load(name,layer):
        meta,=[r for r in manifest["payload_index"] if r["game"]=="ZA" and Path(r["path"]).name==name]
        raw=safe_read(root,meta["path"])
        return source(db,meta,raw,layer,"shared"),raw
    sid,raw=load("pokemon_spawner_data_array.bin","native")
    sp=decode_spawners(raw)
    tid,raw=load("pokemon_spawner_transform_array.bin","native")
    tr=decode_transforms(raw)
    did,raw=load("dimension_wild_pokemon_array.bin","native")
    dim=decode_dimensions(raw)
    _,raw=load("za_spawners.csv","derived_catalog")
    sr=rows_csv(raw,["db","row","id","target_count","spawner_conditions","spawner_ui_conditions"])
    _,raw=load("za_spawner_encounter_edges.csv","derived_catalog")
    er=rows_csv(raw,["spawner_id","encounter_id","weight","additional_level","time","weather","target_conditions","spawner_conditions"])
    _,raw=load("za_dimension_refs.csv","derived_catalog")
    dr=rows_csv(raw,["spawner","type","rank","pattern","pattern_weight","weight"])
    check_spawners(sp,sr,er)
    check_dimensions(dim,dr)
    if (len(sp),len(tr),len(dim),sum(len(r["targets"]) for r in sp))!=(2211,2108,1500,3268):
        raise ValueError("unexpected ZA relationship count")
    enc={r["native_id"]:r["id"] for r in db.execute("SELECT c.id,c.native_id FROM catalog_record c JOIN source s ON s.id=c.source_id WHERE s.game='ZA' AND s.layer='native' AND c.kind='encounter_configuration'")}
    if len(enc)!=1966:
        raise ValueError("ZA encounter index unavailable")
    spids={}
    for r in sp:
        spid=insert(db,"za_spawner",source_id=sid,source_group=r["group"],source_index=r["index"],native_id=r["native_id"],condition_count=r["condition_count"],ui_condition_count=r["ui_condition_count"],properties_json=j({k:v for k,v in r.items() if k!="targets"}))
        spids[r["native_id"]]=spid
        for i,x in enumerate(r["targets"]):
            insert(db,"za_target",spawner_id=spid,target_index=i,encounter_native_id=x["native_id"],encounter_record_id=enc.get(x["native_id"]),weight=x["weight"],max_count=x["max_count"],additional_level=x["additional_level"],time_raw=x["time_raw"],weather_raw=x["weather_raw"],condition_count=x["condition_count"],ui_condition_count=x["ui_condition_count"],properties_json=j(x))
    for r in tr:
        insert(db,"za_transform",source_id=tid,source_group=r["group"],source_index=r["index"],native_name=r["name"],position_hex=r["position_hex"],rotation_hex=r["rotation_hex"],attach_enabled=r["attach_enabled"])
    for r in dim:
        insert(db,"za_dimension_ref",source_id=did,source_group=r["group"],source_index=r["index"],rank_index=r["rank_index"],pattern_index=r["pattern_index"],target_index=r["target_index"],dimension_type=r["dimension_type"],rank_raw=r["rank_raw"],pattern_raw=r["pattern_raw"],pattern_weight=r["pattern_weight"],weight=r["weight"],spawner_native_id=r["spawner_native_id"],spawner_id=spids.get(r["spawner_native_id"]))
    # Pinned data must have all targets resolved; raw unresolved names retained by schema.
    for table,col in (("za_target","encounter_record_id"),("za_dimension_ref","spawner_id")):
        if db.execute(f"SELECT count(*) FROM {table} WHERE {col} IS NULL").fetchone()[0]:
            raise ValueError("unexpected unresolved pinned ZA reference")
