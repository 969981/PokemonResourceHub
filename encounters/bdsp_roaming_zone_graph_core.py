"""Derived BDSP roaming graph from the pinned, fully decoded mvpoke tables."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
from bdsp_roaming_movement_reference import ZoneRow,next_row
from bdsp_masterdata_inventory import PIN,REPO,PREFIX,SOURCES

def extract(doc):
    source=doc["source"]
    path,size,blob=SOURCES["gamesettings"]
    if any(source[k]!=v for k,v in dict(repository=REPO,commit=PIN,path=PREFIX+path,bytes=size,git_blob=blob).items()):
        raise ValueError("gamesettings provenance mismatch")
    editions={}
    for edition,suffix in (("bd","d"),("sp","p")):
        obj=doc["targets"]["FieldEncountTable_"+suffix]
        if obj["status"]!="fully_decoded":raise ValueError("incomplete encounter table")
        rows=obj["data"]["mvpoke"]
        if len(rows)!=29:raise ValueError("roaming row count")
        zones={r["zoneID"] for r in rows}
        if len(zones)!=29:raise ValueError("duplicate zone")
        normalized=[]
        for ordinal,r in enumerate(rows):
            count=r["nextCount"];slots=r["nextZoneID"]
            if type(count) is not int or not 1<=count<=5 or len(slots)!=5:
                raise ValueError("invalid adjacency count")
            if any(type(z) is not int for z in slots) or any(z not in zones for z in slots[:count]):
                raise ValueError("unresolved active neighbor")
            if slots[count:]!=[-1]*(5-count):raise ValueError("padding mismatch")
            if len(set(slots[:count]))!=count or r["zoneID"] in slots[:count]:
                raise ValueError("invalid active links")
            normalized.append((ordinal,r["zoneID"],count,tuple(slots)))
        if sum(r[2] for r in normalized)!=76:raise ValueError("edge count drift")
        editions[edition]=normalized
    if editions["bd"]!=editions["sp"]:raise ValueError("edition graph drift")
    return editions

def create_database(db,editions,source):
    db.executescript("""
    PRAGMA foreign_keys=ON;
    CREATE TABLE node(edition TEXT NOT NULL,ordinal INTEGER NOT NULL,zone_id INTEGER NOT NULL,
      next_count INTEGER NOT NULL CHECK(next_count BETWEEN 1 AND 5),PRIMARY KEY(edition,ordinal),
      UNIQUE(edition,zone_id));
    CREATE TABLE slot(edition TEXT NOT NULL,ordinal INTEGER NOT NULL,slot_index INTEGER NOT NULL,
      zone_id INTEGER NOT NULL,active INTEGER NOT NULL CHECK(active IN (0,1)),
      PRIMARY KEY(edition,ordinal,slot_index),FOREIGN KEY(edition,ordinal) REFERENCES node(edition,ordinal));
    CREATE TABLE provenance(key TEXT PRIMARY KEY,value TEXT NOT NULL);
    """)
    for edition,rows in editions.items():
        for ordinal,zone,count,slots in rows:
            db.execute("INSERT INTO node VALUES(?,?,?,?)",(edition,ordinal,zone,count))
            db.executemany("INSERT INTO slot VALUES(?,?,?,?,?)",
                [(edition,ordinal,i,z,int(i<count)) for i,z in enumerate(slots)])
    db.execute("INSERT INTO provenance VALUES(?,?)",("source",json.dumps(source,sort_keys=True)))
    db.commit()

class RoamingZoneGraphCore:
    def __init__(self,db):self.db=db
    def rows(self,edition):
        if edition not in ("bd","sp"):raise ValueError("unknown edition")
        result=[]
        for ordinal,z,count in self.db.execute("SELECT ordinal,zone_id,next_count FROM node WHERE edition=? ORDER BY ordinal",(edition,)):
            slots=self.db.execute("SELECT slot_index,zone_id,active FROM slot WHERE edition=? AND ordinal=? ORDER BY slot_index",(edition,ordinal)).fetchall()
            if ordinal!=len(result) or [s[0] for s in slots]!=list(range(5)) or [s[2] for s in slots]!=[int(i<count) for i in range(5)]:
                raise ValueError("database row order or active slot drift")
            result.append((ordinal,z,count,tuple(s[1] for s in slots)))
        return result
    def zone_rows(self,edition):
        return [ZoneRow(z,slots[:count]) for _,z,count,slots in self.rows(edition)]
    def next_row(self,edition,index,encount,**rolls):
        return next_row(self.zone_rows(edition),index,encount,**rolls)

def verify(db,editions):
    core=RoamingZoneGraphCore(db)
    for edition,rows in editions.items():
        if core.rows(edition)!=rows:raise ValueError("SQLite graph roundtrip mismatch")
        for i,z,count,slots in rows:
            for j,neighbor in enumerate(slots[:count]):
                target=core.next_row(edition,i,1,branch_roll=1,neighbor_index=j)
                if rows[target][1]!=neighbor:raise ValueError("neighbor transition mismatch")
    if db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)] or db.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("SQLite integrity")
    rows=editions["bd"];links={(z,b) for _,z,n,s in rows for b in s[:n]}
    return dict(nodes=58,raw_slots=290,active_slots=152,padding_slots=138,
        neighbor_transition_matches=152,editions_identical=True,
        nonreciprocal_links=sorted([a,b] for a,b in links if (b,a) not in links),
        source_rows_verified=True,native_runtime_lookup_verified=False,probabilities_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True);p.add_argument("--db",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    if a.db.exists() or a.output.exists():raise ValueError("refusing overwrite")
    doc=json.loads(a.input.read_text(encoding="utf-8"));editions=extract(doc)
    with sqlite3.connect(a.db) as db:create_database(db,editions,doc["source"])
    with sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True) as db:report=verify(db,editions)
    with a.output.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":main()
