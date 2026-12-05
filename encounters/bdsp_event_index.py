"""Lossless script/command/argument/string indexing, no opcode inference."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3

SCHEMA="""
CREATE TABLE asset(id INTEGER PRIMARY KEY,path_id TEXT NOT NULL UNIQUE,name TEXT NOT NULL,source_sha256 TEXT NOT NULL,object_offset INTEGER NOT NULL);
CREATE TABLE script(asset_id INTEGER NOT NULL REFERENCES asset(id),ordinal INTEGER NOT NULL,label TEXT NOT NULL,PRIMARY KEY(asset_id,ordinal));
CREATE TABLE command(asset_id INTEGER NOT NULL,script_ordinal INTEGER NOT NULL,ordinal INTEGER NOT NULL,PRIMARY KEY(asset_id,script_ordinal,ordinal),FOREIGN KEY(asset_id,script_ordinal) REFERENCES script);
CREATE TABLE argument(asset_id INTEGER NOT NULL,script_ordinal INTEGER NOT NULL,command_ordinal INTEGER NOT NULL,ordinal INTEGER NOT NULL,arg_type INTEGER NOT NULL,data INTEGER NOT NULL,PRIMARY KEY(asset_id,script_ordinal,command_ordinal,ordinal),FOREIGN KEY(asset_id,script_ordinal,command_ordinal) REFERENCES command);
CREATE TABLE string_pool(asset_id INTEGER NOT NULL REFERENCES asset(id),ordinal INTEGER NOT NULL,value TEXT NOT NULL,PRIMARY KEY(asset_id,ordinal));
"""
def build(doc,db):
    db.executescript(SCHEMA)
    db.execute("PRAGMA foreign_keys=ON")
    first=Counter()
    argtypes=Counter()
    for node in doc["nodes"]:
        for row in node["rows"]:
            if row["status"]!="fully_consumed":
                raise ValueError("event object decode incomplete")
            d=row["data"]
            if "Scripts" not in d:
                continue
            aid=db.execute("INSERT INTO asset(path_id,name,source_sha256,object_offset) VALUES (?,?,?,?)",
                (row["path_id"],row["name"],row["sha256"],row["offset"])).lastrowid
            db.executemany("INSERT INTO string_pool VALUES (?,?,?)",((aid,i,v) for i,v in enumerate(d["StrList"])))
            for si,s in enumerate(d["Scripts"]):
                db.execute("INSERT INTO script VALUES (?,?,?)",(aid,si,s["Label"]))
                for ci,c in enumerate(s["Commands"]):
                    db.execute("INSERT INTO command VALUES (?,?,?)",(aid,si,ci))
                    for ai,a in enumerate(c["Arg"]):
                        t,v=a["argType"],a["data"]
                        db.execute("INSERT INTO argument VALUES (?,?,?,?,?,?)",(aid,si,ci,ai,t,v))
                        argtypes[t]+=1
                        if ai==0:
                            first[(t,v)]+=1
            strings=[r[0] for r in db.execute("SELECT value FROM string_pool WHERE asset_id=? ORDER BY ordinal",(aid,))]
            scripts=[]
            for si,label in db.execute("SELECT ordinal,label FROM script WHERE asset_id=? ORDER BY ordinal",(aid,)):
                cmds=[]
                for ci, in db.execute("SELECT ordinal FROM command WHERE asset_id=? AND script_ordinal=? ORDER BY ordinal",(aid,si)):
                    args=[dict(argType=t,data=v) for t,v in db.execute("SELECT arg_type,data FROM argument WHERE asset_id=? AND script_ordinal=? AND command_ordinal=? ORDER BY ordinal",(aid,si,ci))]
                    cmds.append(dict(Arg=args))
                scripts.append(dict(Label=label,Commands=cmds))
            if scripts!=d["Scripts"] or strings!=d["StrList"]:
                raise ValueError("event record replay mismatch")
    counts={t:db.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("asset","script","command","argument","string_pool")}
    if counts["asset"]!=856 or db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)] or db.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("event index integrity failure")
    db.commit()
    return dict(counts=counts,arg_types=dict(argtypes),first_argument_types=dict(Counter({t:sum(n for (a,v),n in first.items() if a==t) for t,v in first})),
                distinct_first_argument_pairs=len(first),lossless_replay=True,opcode_mapping_verified=False)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    out=a.output.resolve()
    hub=Path(__file__).resolve().parent.parent
    if out.exists() or hub in (out,*out.parents):
        raise ValueError("new output must be outside Hub")
    with sqlite3.connect(out) as db:
        report=build(json.loads(a.input.read_text(encoding="utf-8")),db)
    print(json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":
    main()
