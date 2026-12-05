"""BDSP strict four-file release gate and local unified generated encounter catalog."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import bdsp_pkl
import bdsp_field_fixed_policy as field
import bdsp_minimap_policy as underground
from bdsp_unity_locator import HERE
from bdsp_masterdata_inventory import read_input
from bdsp_gamesettings_native import extract
from bdsp_masterdata_inventory import inspect

TARGETS={
 "encounter_bd.pkl":(747,5200,26784,"25f2c8cf7bc3ab93bce8612bfa6176ff36cb76e9","4fbb5138ff5aa26d0516d6a6dc10d4e3a544f566bf2c86387a2f36b287d615d0"),
 "encounter_sp.pkl":(747,5199,26780,"66cb1fc24f8eacc57e4937986e8e155a52085989","eb505102bfb6e26f361a7b6d0723ff82b4566b5f50ab2c26e99b62e837193abb"),
 "encounter_bd_underground.pkl":(75,23379,94124,"a3e67576a9fafba57a9b3f50b779572d546c14a4","395765916bde8fdf9a843a03ebaa2dd56df285920f86f2a126d05baaf6724ab0"),
 "encounter_sp_underground.pkl":(75,24144,97184,"66329667bba95d59942ba06c0f87aee2d1cae790","f23a620e310da8f4275ec6848d93d681fedd66ed97c8c4fad3f79596c593a164"),
}
SCHEMA="""
PRAGMA foreign_keys=ON;
CREATE TABLE generated_file(name TEXT PRIMARY KEY,edition TEXT NOT NULL,domain TEXT NOT NULL,bytes INTEGER NOT NULL,
    git_blob TEXT NOT NULL,sha256 TEXT NOT NULL,evidence TEXT NOT NULL);
CREATE TABLE generated_area(file_name TEXT NOT NULL,area_index INTEGER NOT NULL,zone_id INTEGER NOT NULL,
    slot_type INTEGER NOT NULL,reserved INTEGER NOT NULL,PRIMARY KEY(file_name,area_index),
    FOREIGN KEY(file_name) REFERENCES generated_file(name));
CREATE TABLE generated_slot(file_name TEXT NOT NULL,area_index INTEGER NOT NULL,slot_index INTEGER NOT NULL,
    species INTEGER NOT NULL,form INTEGER NOT NULL,level_min INTEGER NOT NULL,level_max INTEGER NOT NULL,reserved_bit10 INTEGER NOT NULL,
    PRIMARY KEY(file_name,area_index,slot_index),FOREIGN KEY(file_name,area_index) REFERENCES generated_area(file_name,area_index));
CREATE INDEX generated_area_zone ON generated_area(zone_id,slot_type);
CREATE INDEX generated_slot_species ON generated_slot(species,form);
CREATE VIEW encounter AS SELECT f.edition,f.domain,a.zone_id,a.slot_type,s.* FROM generated_slot s
    JOIN generated_area a ON a.file_name=s.file_name AND a.area_index=s.area_index
    JOIN generated_file f ON f.name=s.file_name;
"""

def fingerprint(raw):
    doc=bdsp_pkl.decode(raw)
    if bdsp_pkl.encode(doc)!=raw:
        raise ValueError("codec roundtrip mismatch")
    return (len(doc["areas"]),sum(len(a["slots"]) for a in doc["areas"]),len(raw),
            hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest(),hashlib.sha256(raw).hexdigest())

def gate(outputs):
    if set(outputs)!=set(TARGETS):
        raise ValueError("four-file output coverage mismatch")
    results={}
    for name,raw in outputs.items():
        actual=fingerprint(raw)
        if actual!=TARGETS[name]:
            raise ValueError("strict byte gate failed: "+name+" "+repr(actual))
        results[name]=dict(zip(("areas","slots","bytes","git_blob","sha256"),actual),byte_identical=True)
    return results

def build_catalog(db,outputs,results):
    db.executescript(SCHEMA)
    for name,raw in outputs.items():
        t=results[name]
        edition=name.split("_")[1].split(".")[0]
        domain="underground" if "_underground" in name else "field"
        db.execute("INSERT INTO generated_file VALUES (?,?,?,?,?,?,?)",
            (name,edition,domain,t["bytes"],t["git_blob"],t["sha256"],"native_data_reference_calibrated_policy"))
        for i,a in enumerate(bdsp_pkl.decode(raw)["areas"]):
            db.execute("INSERT INTO generated_area VALUES (?,?,?,?,?)",(name,i,a["location"],a["slot_type"],a["reserved"]))
            db.executemany("INSERT INTO generated_slot VALUES (?,?,?,?,?,?,?,?)",(
                (name,i,j,s["species"],s["form"],s["level_min"],s["level_max"],s["reserved_bit10"]) for j,s in enumerate(a["slots"])))
    counts={table:db.execute("SELECT COUNT(*) FROM "+table).fetchone()[0] for table in
            ("generated_file","generated_area","generated_slot")}
    if counts!={"generated_file":4,"generated_area":1644,"generated_slot":57922}:
        raise ValueError("catalog count mismatch")
    if db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)] or db.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("catalog integrity failure")
    # Exact DB -> binary re-encoding, including zero-slot areas and source ordering.
    for name,raw in outputs.items():
        areas=[]
        for i,loc,typ,res in db.execute("SELECT area_index,zone_id,slot_type,reserved FROM generated_area WHERE file_name=? ORDER BY area_index",(name,)):
            slots=[dict(species=s,form=f,level_min=lo,level_max=hi,reserved_bit10=b)
                for s,f,lo,hi,b in db.execute("SELECT species,form,level_min,level_max,reserved_bit10 FROM generated_slot WHERE file_name=? AND area_index=? ORDER BY slot_index",(name,i))]
            areas.append(dict(location=loc,slot_type=typ,reserved=res,slots=slots))
        if bdsp_pkl.encode(dict(schema=bdsp_pkl.SCHEMA,areas=areas))!=raw:
            raise ValueError("catalog binary replay mismatch: "+name)
    db.commit()
    return counts

def source_ug(root):
    manifest=json.loads((HERE/"manifest.json").read_text(encoding="utf-8"))
    meta,=[r for r in manifest["payload_index"] if r["game"]=="BDSP" and r["path"].endswith("/UnderGround/data/ugdata")]
    p=(root/meta["path"]).resolve()
    if root not in p.parents:
        raise ValueError("unsafe source path")
    raw=p.read_bytes()
    if len(raw)!=meta["bytes"] or hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=meta["git_blob"]:
        raise ValueError("ugdata source identity mismatch")
    return raw

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ug-source",type=Path,required=True)
    p.add_argument("--field-source",type=Path,help="local BDSP_Resources; omit to fetch pinned public gamesettings/masterdatas")
    p.add_argument("--output",type=Path,required=True,help="new output directory")
    a=p.parse_args()
    out=a.output.resolve()
    roots=[HERE.parent,a.ug_source.resolve()]+([a.field_source.resolve()] if a.field_source else [])
    if any(r in (out,*out.parents) for r in roots) or out.exists():
        raise ValueError("new output must be outside Hub and source trees")
    graw,gmeta=read_input("gamesettings",a.field_source)
    mraw,mmeta=read_input("masterdatas",a.field_source)
    g=extract(graw)["targets"]
    m=inspect(mraw,"masterdatas")["typed"]["HoneyTree"]["sheets"]
    uraw=source_ug(a.ug_source.resolve())
    ureceipt,uoutputs=underground.generate(uraw)
    outputs={f"encounter_{e}_underground.pkl":raw for e,raw in uoutputs.items()}
    zui={}
    for e,name in (("bd","FieldEncountTable_d"),("sp","FieldEncountTable_p")):
        if g[name]["status"]!="fully_decoded":
            raise ValueError("incomplete native field decode")
        data=g[name]["data"]
        doc,conflicts=field.generate(data,m)
        if conflicts:
            raise ValueError("duplicate zone conflict")
        outputs[f"encounter_{e}.pkl"]=bdsp_pkl.encode(doc)
        zui[e]={str(k):list(v) for k,v in field.native_unown_policy(data).items()}
    results=gate(outputs)
    # Write only after all four outputs pass hashes.
    out.mkdir(parents=True,exist_ok=False)
    with sqlite3.connect(out/"bdsp-generated.sqlite") as db:
        counts=build_catalog(db,outputs,results)
    for name,raw in outputs.items():
        (out/name).write_bytes(raw)
    report=dict(schema=1,files=results,counts=counts,source=dict(gamesettings=gmeta,masterdatas=mmeta,
        ugdata_sha256=hashlib.sha256(uraw).hexdigest()),zui=zui,
        generated_catalog_binary_replay=True,reference_payload_read=False,policy_reference_calibrated=True,
        runtime_verified=False,integrated_hub_schema=False)
    (out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,sort_keys=True),flush=True)

if __name__=="__main__":
    main()
