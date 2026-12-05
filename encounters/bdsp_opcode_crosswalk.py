"""Join original NAME enum to script commands; independently audit native pointer-array candidates."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import re
import sqlite3

from bdsp_nso_codegen import NSO,load

FOCUS=re.compile(r"ADD_MOVE_POKE|ENCOUNT|BATTLE|LEGEND|STATIC|FIXED|POKE_LEVEL",re.I)
SCHEMA="""
CREATE TABLE opcode(value INTEGER PRIMARY KEY,occurrences INTEGER NOT NULL,enum_names_json TEXT NOT NULL,handler_candidates_json TEXT NOT NULL);
CREATE TABLE event_command(asset_id INTEGER NOT NULL,script_ordinal INTEGER NOT NULL,command_ordinal INTEGER NOT NULL,opcode INTEGER REFERENCES opcode(value),raw_arg_count INTEGER NOT NULL,PRIMARY KEY(asset_id,script_ordinal,command_ordinal));
CREATE INDEX event_command_opcode ON event_command(opcode);
"""

def project(events,enums,mapping,out):
    e,=[x for x in enums["enums"] if x["index"]==11243 and x["name"]=="NAME" and x["image"]=="Assembly-CSharp.dll"]
    if len(e["members"])!=1236 or any(x["value"] is None for x in e["members"]):
        raise ValueError("NAME enum coverage mismatch")
    enum_names=defaultdict(list)
    for x in e["members"]:
        enum_names[x["value"]].append(x["name"])
    cand,=[x for x in enums["candidates"] if x["type_index"]==11243]
    module,=mapping["candidates"]
    native={m["method_index"]:m for m in module["selected_methods"]}
    handlers=defaultdict(list)
    for x in cand["matches"]:
        m=native.get(x["method_index"])
        if m is None or m["token"]!=x["method_token"] or m["name"]!=x["handler"]:
            raise ValueError("handler identity mismatch")
        handlers[x["opcode_candidate"]].append(dict(**x,rva=m["rva"]))
    out.executescript(SCHEMA)
    out.execute("PRAGMA foreign_keys=ON")
    counts=dict(events.execute("SELECT data,count(*) FROM argument WHERE ordinal=0 AND arg_type=0 GROUP BY data"))
    if len(counts)!=867 or sum(counts.values())!=64741:
        raise ValueError("unexpected observed opcode count")
    for val,n in sorted(counts.items()):
        out.execute("INSERT INTO opcode VALUES (?,?,?,?)",(val,n,json.dumps(enum_names[val]),json.dumps(handlers[val])))
    rows=events.execute("""SELECT c.asset_id,c.script_ordinal,c.ordinal,
        count(a.ordinal),max(CASE WHEN a.ordinal=0 AND a.arg_type=0 THEN a.data END)
        FROM command c LEFT JOIN argument a ON a.asset_id=c.asset_id AND a.script_ordinal=c.script_ordinal AND a.command_ordinal=c.ordinal
        GROUP BY c.asset_id,c.script_ordinal,c.ordinal ORDER BY c.asset_id,c.script_ordinal,c.ordinal""")
    out.executemany("INSERT INTO event_command VALUES (?,?,?,?,?)",((a,s,c,v,n) for a,s,c,n,v in rows))
    if out.execute("SELECT count(*) FROM event_command").fetchone()[0]!=64745:
        raise ValueError("command count mismatch")
    if out.execute("SELECT count(*) FROM event_command WHERE opcode IS NULL AND raw_arg_count=0").fetchone()[0]!=4:
        raise ValueError("empty command count mismatch")
    if dict(out.execute("SELECT opcode,count(*) FROM event_command WHERE opcode IS NOT NULL GROUP BY opcode"))!=counts:
        raise ValueError("opcode frequency replay mismatch")
    if out.execute("PRAGMA foreign_key_check").fetchall() or out.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
        raise ValueError("opcode index integrity")
    out.commit()
    focus=[]
    for val,n in sorted(counts.items()):
        if not any(FOCUS.search(s) for s in enum_names[val]):
            continue
        shapes=Counter()
        for aid,si,ci in out.execute("SELECT asset_id,script_ordinal,command_ordinal FROM event_command WHERE opcode=?",(val,)):
            args=list(events.execute("SELECT arg_type,data FROM argument WHERE asset_id=? AND script_ordinal=? AND command_ordinal=? ORDER BY ordinal",(aid,si,ci)))
            if not args or args[0]!=(0,val):
                raise ValueError("command replay mismatch")
            shapes[tuple(t for t,v in args[1:])]+=1
        focus.append(dict(opcode=val,enum_names=enum_names[val],occurrences=n,handler_candidates=handlers[val],
            operand_type_shapes=[dict(types=list(k),count=v) for k,v in sorted(shapes.items())]))
    return dict(observed_values=len(counts),enum_named_values=sum(bool(enum_names[v]) for v in counts),
        enum_named_commands=sum(n for v,n in counts.items() if enum_names[v]),
        handler_candidate_values=sum(bool(handlers[v]) for v in counts),
        handler_candidate_commands=sum(n for v,n in counts.items() if handlers[v]),
        unresolved_values=[dict(value=v,count=n) for v,n in counts.items() if not enum_names[v]],
        focus=focus,dispatch_verified=False),handlers,module

def native_pointer_audit(nso,handlers,module):
    # Vote for opcode-indexed arrays by relocation destination minus opcode*8.
    # Exclude the known method RID table: ordinal correlation is not dispatch evidence.
    by_rva=defaultdict(set)
    for opcode,hs in handlers.items():
        if len(hs)==1 and hs[0]["rva"] and opcode>=0:
            by_rva[hs[0]["rva"]].add(opcode)
    lo=module["method_table_rva"]
    hi=lo+8*module["method_count"]
    votes=defaultdict(set)
    for dst,target in nso.reloc.items():
        if lo<=dst<hi:
            continue
        for opcode in by_rva.get(target,()):
            base=dst-opcode*8
            if base>=0 and base%8==0:
                votes[base].add(opcode)
    ranked=[]
    for base,opcodes in sorted(votes.items(),key=lambda x:(-len(x[1]),x[0]))[:20]:
        if len(opcodes)<3:
            continue
        matches=[]
        for opcode in sorted(opcodes):
            hs=handlers[opcode]
            if nso.ptr(base+opcode*8)==hs[0]["rva"]:
                matches.append(opcode)
        ranked.append(dict(base_rva=base,relocation_supported_matches=len(matches),matched_opcodes=matches))
    return dict(handler_rvas=len(by_rva),candidate_arrays=ranked,excluded_method_table=True,dispatch_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path)
    g.add_argument("--public-pinned",action="store_true")
    p.add_argument("--events",type=Path,required=True)
    p.add_argument("--enums",type=Path,required=True)
    p.add_argument("--mapping",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    a=p.parse_args()
    root=a.source.resolve() if a.source else None
    hub=Path(__file__).resolve().parent.parent
    for out in (a.output.resolve(),a.report.resolve()):
        if out.exists() or any(r in (out,*out.parents) for r in (root,hub) if r is not None):
            raise ValueError("new output must be outside Hub/source")
    with sqlite3.connect(a.events.resolve().as_uri()+"?mode=ro",uri=True) as events,sqlite3.connect(a.output) as out:
        report,handlers,module=project(events,json.loads(a.enums.read_text(encoding="utf-8")),json.loads(a.mapping.read_text(encoding="utf-8")),out)
    nso=NSO(load(root))
    nso.dynamic()
    report["native_pointer_audit"]=native_pointer_audit(nso,handlers,module)
    with a.report.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2)
    print(json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":
    main()
