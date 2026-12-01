"""Provenance-preserving encounter event operand audit; no inferred operand semantics."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import re
import sqlite3

FOCUS=re.compile(r"ADD_MOVE_POKE|ENCOUNT|LEGEND|BATTLE|SEACRET_POKE|STATIC|FIXED",re.I)
def audit(events,crosswalk):
    vals={}
    focus={}
    for op,n,names,handlers in crosswalk.execute("SELECT value,occurrences,enum_names_json,handler_candidates_json FROM opcode"):
        vals[op]=n
        names=json.loads(names)
        handlers=json.loads(handlers)
        if not names or any(FOCUS.search(s) for s in names):
            focus[op]=dict(names=names,handlers=handlers,occurrences=n)
    summary={}
    detail=[]
    for op,row in sorted(focus.items()):
        shapes=Counter()
        distinct_assets=set()
        distinct_scripts=set()
        args_count=0
        rows=list(crosswalk.execute("SELECT asset_id,script_ordinal,command_ordinal,raw_arg_count FROM event_command WHERE opcode=? ORDER BY asset_id,script_ordinal,command_ordinal",(op,)))
        if len(rows)!=row["occurrences"]:
            raise ValueError("command occurrence mismatch")
        for aid,si,ci,n in rows:
            identity=events.execute("SELECT a.path_id,a.name,a.source_sha256,s.label FROM asset a JOIN script s ON s.asset_id=a.id WHERE a.id=? AND s.ordinal=?",(aid,si)).fetchone()
            if identity is None:
                raise ValueError("missing source script")
            args=list(events.execute("SELECT ordinal,arg_type,data FROM argument WHERE asset_id=? AND script_ordinal=? AND command_ordinal=? ORDER BY ordinal",(aid,si,ci)))
            if len(args)!=n or not args or args[0]!=(0,0,op) or [x[0] for x in args]!=list(range(n)):
                raise ValueError("argument identity mismatch")
            shapes[tuple(t for _,t,_ in args[1:])]+=1
            distinct_assets.add(aid)
            distinct_scripts.add((aid,si))
            args_count+=n-1
            detail.append(dict(opcode=op,asset_id=aid,script_ordinal=si,command_ordinal=ci,
                path_id=identity[0],asset_name=identity[1],object_sha256=identity[2],label=identity[3],
                operands=[dict(ordinal=o,arg_type=t,data=v) for o,t,v in args[1:]]))
        summary[op]=dict(**row,assets=len(distinct_assets),scripts=len(distinct_scripts),operands=args_count,
            shapes=[dict(types=list(k),count=v) for k,v in sorted(shapes.items())])
    return dict(opcodes=summary,rows=detail,semantic_operands_verified=False,dispatch_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--events",type=Path,required=True)
    p.add_argument("--crosswalk",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    out=a.output.resolve()
    hub=Path(__file__).resolve().parent.parent
    if out.exists() or hub in (out,*out.parents):
        raise ValueError("new output must be outside Hub")
    with sqlite3.connect(a.events.resolve().as_uri()+"?mode=ro",uri=True) as events,sqlite3.connect(a.crosswalk.resolve().as_uri()+"?mode=ro",uri=True) as crosswalk:
        report=audit(events,crosswalk)
    with out.open("x",encoding="utf-8") as f:
        json.dump(report,f)
    focus=[dict(opcode=k,**v) for k,v in report["opcodes"].items() if not v["names"] or any("ADD_MOVE_POKE" in s for s in v["names"])]
    print(json.dumps(dict(focus_opcode_count=len(report["opcodes"]),focus_command_count=len(report["rows"]),
        unresolved_and_roaming=focus,semantic_operands_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":
    main()
