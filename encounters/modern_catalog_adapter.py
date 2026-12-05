"""Pinned ZA native table + derived crosswalk and SWSH derived event catalogs."""
import csv
import io
import sys
from pathlib import Path
from collections import Counter
from lgpe_native import HERE

sys.path.insert(0,str(HERE/"upstream/ZA/scripts/encounters"))
from za_resource_inspect import FB

ZA_BIN="encount_data_array.bin"
ZA_CSV="za_encounters.csv"
ZA_HEADER="db,row,id,dev,national,form,level_min,level_max,gender,rare,nature,alpha,own_conditions,linked_spawners,official_pkl_covered,official_template,category".split(",")
SWSH={"gift_encounters.csv":("gift",31,"Hash1"),"static_encounters.csv":("static",647,"EncounterID"),"trade_encounters.csv":("trade",23,"Hash0")}

def rows_csv(raw,required,exact=False):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""))
    headers=reader.fieldnames or []
    if len(headers)!=len(set(headers)) or not set(required)<=set(headers) or (exact and headers!=required):
        raise ValueError("unexpected CSV headers")
    rows=list(reader)
    if any(None in r or any(v is None for v in r.values()) for r in rows):
        raise ValueError("malformed CSV row")
    return rows

def decode_za(raw):
    f=FB(raw)
    out=[]
    for g,group in enumerate(f.tables(f.root(),0)):
        for i,t in enumerate(f.tables(group,0)):
            out.append(dict(db=g,row=i,id=f.string(t,0),dev=f.number(t,1),
                level_min=f.number(t,2),level_max=f.number(t,3),gender=f.number(t,4),
                form=f.number(t,5),rare=f.number(t,6),nature=f.number(t,8),
                alpha=f.number(t,11,"f32"),boost=f.number(t,12),own_conditions=f.vec(t,13)[1]))
    return out

def match_za(native,derived):
    index={}
    for r in native:
        k=(r["db"],r["row"])
        if k in index:
            raise ValueError("duplicate native key")
        index[k]=r
    seen=set()
    for r in derived:
        key=(int(r["db"]),int(r["row"]))
        if key in seen or key not in index:
            raise ValueError("invalid derived key")
        seen.add(key)
        n=index[key]
        if r["id"]!=n["id"] or any(int(r[k])!=n[k] for k in ("dev","form","level_min","level_max","gender","nature")) or int(r["rare"],16)!=n["rare"]:
            raise ValueError("ZA native/derived mismatch "+str(key))
    if seen!=set(index):
        raise ValueError("incomplete ZA derived coverage")

def add_za(db,root,manifest,source,insert,j,safe_read):
    def load(name,layer):
        meta,=[r for r in manifest["payload_index"] if r["game"]=="ZA" and Path(r["path"]).name==name]
        raw=safe_read(root,meta["path"])
        return source(db,meta,raw,layer,"shared"),raw
    sid,raw=load(ZA_BIN,"native")
    did,csvraw=load(ZA_CSV,"derived_catalog")
    ns=decode_za(raw)
    ds=rows_csv(csvraw,ZA_HEADER,exact=True)
    if len(ns)!=1966 or len(ds)!=1966:
        raise ValueError("unexpected ZA record count")
    match_za(ns,ds)
    ids={}
    for r in ns:
        key=r["db"],r["row"]
        ids[key]=insert(db,"catalog_record",source_id=sid,source_group=key[0],source_index=key[1],
            kind="encounter_configuration",native_id=r["id"],native_dev_no=r["dev"],native_form=r["form"],
            level_min=r["level_min"],level_max=r["level_max"],evidence_status="native_static_configuration",
            properties_json=j(r))
    for r in ds:
        key=int(r["db"]),int(r["row"])
        insert(db,"catalog_record",source_id=did,source_group=key[0],source_index=key[1],
            kind="encounter_crosswalk",native_id=r["id"],native_dev_no=int(r["dev"]),native_form=int(r["form"]),
            national_species_candidate=int(r["national"]),level_min=int(r["level_min"]),level_max=int(r["level_max"]),
            category=r["category"],native_record_id=ids[key],evidence_status="derived_crosswalk_not_runtime_verified",
            properties_json=j(r))

def add_swsh(db,root,manifest,source,insert,j,safe_read):
    for name,(kind,count,hashkey) in SWSH.items():
        meta,=[r for r in manifest["payload_index"] if r["game"]=="SWSH" and Path(r["path"]).name==name]
        raw=safe_read(root,meta["path"])
        sid=source(db,meta,raw,"derived_catalog","shared")
        rs=rows_csv(raw,["record_index","Species","Form","Level",hashkey])
        if len(rs)!=count or {int(r["record_index"]) for r in rs}!=set(range(count)):
            raise ValueError("unexpected SWSH catalog count/index")
        for r in rs:
            h=int(r[hashkey])
            if not 0<=h<2**64:
                raise ValueError("invalid source hash")
            insert(db,"catalog_record",source_id=sid,source_group=0,source_index=int(r["record_index"]),
                kind=kind,native_id=f"{h:016x}",native_species=int(r["Species"]),native_form=int(r["Form"]),
                level_min=int(r["Level"]),level_max=int(r["Level"]),
                evidence_status="pinned_rom_derived_catalog_not_redecoded",properties_json=j(r))
