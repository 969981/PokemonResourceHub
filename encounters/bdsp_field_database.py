"""Lossless native field encounter SQLite sidecar and pinned reference comparison.

Candidate comparisons ignore forms deliberately, never confer runtime legality.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sqlite3
import urllib.request
import bdsp_pkl
from bdsp_unity_locator import HERE
from verify_reference_pkl import PIN,FILES

MONS_FIELDS=("ground_mons","tairyo","day","night","swayGrass","gbaRuby","gbaSapp",
             "gbaEme","gbaFire","gbaLeaf","water_mons","boro_mons","ii_mons","sugoi_mons")
RATE_FIELDS={"ground_mons":"encRate_gr","water_mons":"encRate_wat","boro_mons":"encRate_turi_boro",
             "ii_mons":"encRate_turi_ii","sugoi_mons":"encRate_sugoi"}
SHEET_COUNTS={"table":183,"urayama":16,"mistu":6,"honeytree":4,"safari":64,"mvpoke":29,"legendpoke":37,"zui":18}
METHODS={2:"water_mons",3:"boro_mons",4:"ii_mons",5:"sugoi_mons"}
GROUND={
 "base":("ground_mons",),
 "time":("ground_mons","day","night"),
 "time_swarm":("ground_mons","day","night","tairyo"),
 "time_swarm_radar":("ground_mons","day","night","tairyo","swayGrass"),
 "all_ground":MONS_FIELDS[:10],
}
SCHEMA="""
PRAGMA foreign_keys=ON;
CREATE TABLE source_object(name TEXT PRIMARY KEY,path_id TEXT NOT NULL,properties_json TEXT NOT NULL);
CREATE TABLE field_region(edition TEXT NOT NULL,source_index INTEGER NOT NULL,zone_id INTEGER NOT NULL,
    properties_json TEXT NOT NULL,PRIMARY KEY(edition,source_index));
CREATE TABLE field_slot(edition TEXT NOT NULL,region_index INTEGER NOT NULL,field TEXT NOT NULL,slot_index INTEGER NOT NULL,
    species INTEGER NOT NULL,level_min INTEGER NOT NULL,level_max INTEGER NOT NULL,rate INTEGER,
    PRIMARY KEY(edition,region_index,field,slot_index),
    FOREIGN KEY(edition,region_index) REFERENCES field_region(edition,source_index));
CREATE TABLE field_aux(edition TEXT NOT NULL,sheet TEXT NOT NULL,source_index INTEGER NOT NULL,properties_json TEXT NOT NULL,
    PRIMARY KEY(edition,sheet,source_index));
CREATE TABLE map_zone(source_index INTEGER PRIMARY KEY,zone_id INTEGER NOT NULL,properties_json TEXT NOT NULL);
CREATE INDEX field_region_zone ON field_region(edition,zone_id);
CREATE INDEX map_zone_id ON map_zone(zone_id);
CREATE VIEW native_positive_slot AS SELECT s.*,r.zone_id FROM field_slot s JOIN field_region r
    ON s.edition=r.edition AND s.region_index=r.source_index WHERE s.species>0;
"""
def dump(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False)

def require_target(doc,name):
    target=doc["targets"][name]
    if target["status"]!="fully_decoded":
        raise ValueError("target not fully decoded: "+name)
    return target

def populate(db,doc):
    db.executescript(SCHEMA)
    stats={}
    for name in ("FieldEncountTable_d","FieldEncountTable_p","MapInfo","GameSettings","MapAttributeTable"):
        t=require_target(doc,name)
        db.execute("INSERT INTO source_object VALUES (?,?,?)",(name,t["path_id"],dump(t["data"])))
    settings=require_target(doc,"GameSettings")["data"]
    for key,name in (("fieldEncountTable_d","FieldEncountTable_d"),("fieldEncountTable_p","FieldEncountTable_p"),("mapInfo","MapInfo"),("mapAttributeTable","MapAttributeTable")):
        p=settings[key]
        if p["m_FileID"]!=0 or str(p["m_PathID"])!=doc["targets"][name]["path_id"]:
            raise ValueError("GameSettings pointer mismatch: "+key)
    zones=require_target(doc,"MapInfo")["data"]["ZoneData"]
    if len(zones)!=658:
        raise ValueError("pinned zone count changed")
    db.executemany("INSERT INTO map_zone VALUES (?,?,?)",((i,r["ZoneID"],dump(r)) for i,r in enumerate(zones)))
    for edition,name in (("bd","FieldEncountTable_d"),("sp","FieldEncountTable_p")):
        d=require_target(doc,name)["data"]
        if {k:len(d[k]) for k in SHEET_COUNTS}!=SHEET_COUNTS:
            raise ValueError("pinned sheet count changed")
        counts={f:Counter() for f in MONS_FIELDS}
        for i,r in enumerate(d["table"]):
            db.execute("INSERT INTO field_region VALUES (?,?,?,?)",(edition,i,r["zoneID"],dump(r)))
            for f in MONS_FIELDS:
                counts[f]["length_"+str(len(r[f]))]+=1
                for j,s in enumerate(r[f]):
                    if set(s)!={"monsNo","minlv","maxlv"}:
                        raise ValueError("unexpected MonsLv structure")
                    counts[f]["slots"]+=1
                    counts[f]["positive" if s["monsNo"]>0 else "nonpositive"]+=1
                    if s["monsNo"]>0 and not 1<=s["minlv"]<=s["maxlv"]<=100:
                        counts[f]["positive_invalid_level"]+=1
                    db.execute("INSERT INTO field_slot VALUES (?,?,?,?,?,?,?,?)",
                        (edition,i,f,j,s["monsNo"],s["minlv"],s["maxlv"],r.get(RATE_FIELDS.get(f,""))))
        for sheet in SHEET_COUNTS:
            if sheet!="table":
                db.executemany("INSERT INTO field_aux VALUES (?,?,?,?)",((edition,sheet,i,dump(r)) for i,r in enumerate(d[sheet])))
        stats[edition]=dict(regions=len(d["table"]),fields={k:dict(v) for k,v in counts.items()},
             distinct_zones=len({r["zoneID"] for r in d["table"]}),
             unmapped_zones=sorted({r["zoneID"] for r in d["table"]}-{r["ZoneID"] for r in zones}))
    if db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)] or db.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("SQLite integrity failure")
    db.commit()
    return stats

def download_reference(edition):
    gen,name,blob,size=next(r for r in FILES if r[1]==edition)
    url=f"https://raw.githubusercontent.com/kwsch/PKHeX/{PIN}/PKHeX.Core/Resources/legality/wild/{gen}/encounter_{name}.pkl"
    with urllib.request.urlopen(url,timeout=60) as f:
        raw=f.read(size+1)
    if len(raw)!=size or hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=blob:
        raise ValueError("reference identity mismatch")
    return bdsp_pkl.decode(raw)

def stable_unique(items):
    return list(dict.fromkeys(items))

def compare(db,edition,reference):
    native=defaultdict(list)
    for idx,loc,props in db.execute("SELECT source_index,zone_id,properties_json FROM field_region WHERE edition=? ORDER BY source_index",(edition,)):
        native[loc].append((idx,json.loads(props)))
    per=defaultdict(Counter)
    examples=[]
    details=[]
    for a in reference["areas"]:
        loc,t=a["location"],a["slot_type"]
        slots=[(s["species"],s["level_min"],s["level_max"]) for s in a["slots"]]
        keyset=set(slots)
        stats=per[t]
        stats["areas"]+=1
        stats["slots"]+=len(slots)
        stats["nonbase_slots"]+=sum(s["form"]!=0 for s in a["slots"])
        if not slots:
            stats["empty"]+=1
        if loc not in native:
            stats["no_native_zone"]+=1
        policies=GROUND if t==1 else {"method":(METHODS[t],)} if t in METHODS else {}
        trials=[]
        for idx,r in native.get(loc,[]):
            for policy,fields in policies.items():
                candidate=stable_unique((s["monsNo"],s["minlv"],s["maxlv"]) for f in fields for s in r[f] if s["monsNo"]>0)
                c=set(candidate)
                extra=sorted(c-keyset)
                missing=sorted(keyset-c)
                trials.append(dict(region_index=idx,policy=policy,extra=extra,missing=missing,
                     distance=len(extra)+len(missing),ordered_equal=candidate==stable_unique(slots)))
        best=min((r["distance"] for r in trials),default=None)
        winners=[r for r in trials if r["distance"]==best]
        if winners:
            stats["compared"]+=1
            stats["exact_collapsed_set"]+=best==0
            stats["exact_collapsed_order"]+=any(r["ordered_equal"] for r in winners)
        if best!=0 and len(examples)<12:
            examples.append(dict(location=loc,slot_type=t,best=winners[:2]))
        details.append(dict(location=loc,slot_type=t,best_distance=best,candidates=winners))
    return dict(by_type={k:dict(v) for k,v in sorted(per.items())},examples=examples,details=details,
                forms_collapsed=True,legality_proven=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    for path in (a.db,a.output):
        if HERE.parent in (path.resolve(),*path.resolve().parents) or path.exists():
            raise ValueError("new output must be outside Hub")
    doc=json.loads(a.input.read_text(encoding="utf-8"))
    with sqlite3.connect(a.db) as db:
        stats=populate(db,doc)
        comparison={e:compare(db,e,download_reference(e)) for e in ("bd","sp")}
    report=dict(schema=1,native=stats,reference_comparison=comparison,reference_input_used_for_audit_only=True,
                pkl_generated=False,runtime_verified=False)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2)
        f.write("\n")
    print(json.dumps(dict(native=stats,comparison={e:{"by_type":v["by_type"],"examples":v["examples"]} for e,v in comparison.items()}),sort_keys=True))

if __name__=="__main__":
    main()
