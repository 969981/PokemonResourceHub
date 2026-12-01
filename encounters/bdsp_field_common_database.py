"""Bind original FieldCommon.ParamIndx constants to fully decoded Float32 array."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sqlite3
import struct

FOCUS=("MVPokeEncMoveRate","MVPokeEncRate")
def join(config,enums):
    e,=[x for x in enums["enums"] if x["index"]==6035 and x["namespace"]=="FieldCommon" and x["name"]=="ParamIndx"]
    r,=[x for x in config["assets"]["masterdatas"]["rows"] if x["name"]=="FieldCommonParam" and x["status"]=="fully_decoded"]
    if str(r["path_id"])!="6649315624937146328":
        raise ValueError("native object identity")
    data=r["data"]["data"]
    if len(data)!=281 or any(set(x)!={"param"} or not math.isfinite(x["param"]) for x in data):
        raise ValueError("native parameter coverage")
    names=defaultdict(list)
    outside=[]
    for m in e["members"]:
        i=m["value"]
        if not isinstance(i,int):
            raise ValueError("enum constant missing")
        if 0<=i<len(data):
            names[i].append(m["name"])
        else:
            outside.append(dict(name=m["name"],index=i))
    rows=[dict(index=i,names=names[i],value=x["param"],float32_hex=struct.pack("<f",x["param"]).hex()) for i,x in enumerate(data)]
    focus={}
    for n in FOCUS:
        matches=[x for x in rows if n in x["names"]]
        if len(matches)!=1:
            raise ValueError("focus index not unique")
        focus[n]=matches[0]
    return dict(rows=rows,focus=focus,outside_enum_members=outside,named_slots=sum(bool(x["names"]) for x in rows),
        enum_members=len(e["members"]),source_blob=r["source_blob"],path_id=r["path_id"],runtime_probability_verified=False)
def build(report,db):
    db.executescript("""
    CREATE TABLE parameter(idx INTEGER PRIMARY KEY,value REAL NOT NULL,raw_float32 BLOB NOT NULL);
    CREATE TABLE parameter_name(idx INTEGER NOT NULL REFERENCES parameter(idx),name TEXT NOT NULL,PRIMARY KEY(idx,name));
    """)
    db.execute("PRAGMA foreign_keys=ON")
    for r in report["rows"]:
        db.execute("INSERT INTO parameter VALUES (?,?,?)",(r["index"],r["value"],bytes.fromhex(r["float32_hex"])))
        db.executemany("INSERT INTO parameter_name VALUES (?,?)",((r["index"],n) for n in r["names"]))
    for i,v,b in db.execute("SELECT idx,value,raw_float32 FROM parameter ORDER BY idx"):
        r=report["rows"][i]
        if struct.pack("<f",v)!=b or b.hex()!=r["float32_hex"]:
            raise ValueError("float32 roundtrip mismatch")
        if sorted(r["names"])!=[x[0] for x in db.execute("SELECT name FROM parameter_name WHERE idx=? ORDER BY name",(i,))]:
            raise ValueError("enum alias mismatch")
    if db.execute("PRAGMA foreign_key_check").fetchall() or db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
        raise ValueError("parameter DB integrity")
    db.commit()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,required=True)
    p.add_argument("--enums",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    out=a.output.resolve()
    hub=Path(__file__).resolve().parent.parent
    if out.exists() or hub in (out,*out.parents):
        raise ValueError("new output must be outside Hub")
    report=join(json.loads(a.config.read_text(encoding="utf-8")),json.loads(a.enums.read_text(encoding="utf-8")))
    with sqlite3.connect(out) as db:
        build(report,db)
    print(json.dumps({k:v for k,v in report.items() if k!="rows"}|{"slots":len(report["rows"]),"lossless_replay":True},sort_keys=True),flush=True)
if __name__=="__main__":
    main()
