"""Audit exact roaming script operands and unknown negative instruction positions."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3

def audit(db,report):
    roaming=[r for r in report["rows"] if r["opcode"]==635]
    negative=[r for r in report["rows"] if r["opcode"]==-1]
    if len(roaming)!=2 or len(negative)!=88:
        raise ValueError("focus occurrence coverage")
    def command(a,s,c):
        return [dict(ordinal=o,arg_type=t,data=v) for o,t,v in db.execute(
            "SELECT ordinal,arg_type,data FROM argument WHERE asset_id=? AND script_ordinal=? AND command_ordinal=? ORDER BY ordinal",(a,s,c))]
    def count(a,s):
        return db.execute("SELECT count(*) FROM command WHERE asset_id=? AND script_ordinal=?",(a,s)).fetchone()[0]
    cases=[]
    for r in roaming:
        a,s,c=(r[k] for k in ("asset_id","script_ordinal","command_ordinal"))
        args=command(a,s,c)
        if len(args)!=2 or args[0]!=dict(ordinal=0,arg_type=0,data=635) or args[1]["arg_type"]!=1 or args[1:]!=r["operands"]:
            raise ValueError("roaming command replay")
        n=count(a,s)
        cases.append(dict(asset_name=r["asset_name"],path_id=r["path_id"],label=r["label"],script_ordinal=s,
            command_ordinal=c,command_count=n,raw_operand=args[1],
            neighbor_opcodes=[dict(relative_index=i-c,first_arg=command(a,s,i)[:1]) for i in range(max(0,c-2),min(n,c+3)) if i!=c]))
    positions=Counter()
    shapes=Counter()
    adjacent=Counter()
    for r in negative:
        a,s,c=(r[k] for k in ("asset_id","script_ordinal","command_ordinal"))
        n=count(a,s)
        args=command(a,s,c)
        if not args or args[0]!=dict(ordinal=0,arg_type=0,data=-1) or args[1:]!=r["operands"]:
            raise ValueError("negative command replay")
        position="only" if n==1 else "first" if c==0 else "last" if c==n-1 else "interior"
        positions[position]+=1
        shapes[(position,tuple(x["arg_type"] for x in args[1:]))]+=1
        for delta in (-1,1):
            if 0<=c+delta<n:
                first=command(a,s,c+delta)[:1]
                adjacent[(delta,first[0]["data"] if first and first[0]["arg_type"]==0 else None)]+=1
    return dict(roaming_cases=cases,negative_positions=dict(positions),
        negative_position_shapes=[dict(position=p,types=list(ts),count=n) for (p,ts),n in sorted(shapes.items())],
        negative_neighbor_frequencies=[dict(delta=k[0],opcode=k[1],count=v) for k,v in adjacent.most_common(20)],
        operand_semantics_verified=False,negative_semantics_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--events",type=Path,required=True)
    p.add_argument("--operands",type=Path,required=True)
    a=p.parse_args()
    with sqlite3.connect(a.events.resolve().as_uri()+"?mode=ro",uri=True) as db:
        report=audit(db,json.loads(a.operands.read_text(encoding="utf-8")))
    print(json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":
    main()
