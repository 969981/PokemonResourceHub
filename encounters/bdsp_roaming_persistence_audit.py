"""Original OnPostBattle write-site and save-owner candidate audit.

CFG reachability overapproximates conditional branches and calls. It is not
a proof of a feasible runtime path or a disk serialization contract.
"""
import argparse
from collections import deque, defaultdict
import json
import hashlib
from pathlib import Path
import re
from bdsp_roaming_battle_dispatch import ROOT, HASH, VALUES, EXPECTED_BOUNDARIES
from bdsp_roaming_save_provenance import direct_refs, owner_of

WRITES = {46385032:(32542992,3),46386060:(32542992,2),46386404:(32541536,0)}
ARG_SITES = {46385032:46385020,46386060:46386048,46386404:46386396}
GUARDS = {46384380:(5,False),46386320:(1,True)}
INDIRECT = {46385516:0x3ddab0c,46385616:0x3ddab08}

def target(operand):
    return int(operand.split(",")[-1].strip().removeprefix("#"),0)

def graph(ops, tables, value):
    edges={}
    unresolved=[]
    for pc,(op,args) in ops.items():
        if op in ("ret","eret","brk"):
            dest=[]
        elif op=="br":
            table=tables.get(INDIRECT.get(pc))
            if table is None:
                unresolved.append(pc);dest=[]
            elif pc==46385516:
                # The second table consumes the battle result loaded from +0xd4.
                dest=[table["targets"][value]["target"] if value<len(table["targets"]) else table["fallback"]]
            else:
                # The first table's index origin is not established here.
                dest=[x["target"] for x in table["targets"]]+[table["fallback"]]
        elif op=="b":
            dest=[target(args)]
        elif op.startswith("b.") or op in ("cbz","cbnz","tbz","tbnz"):
            dest=[pc+4,target(args)]
            if pc in GUARDS:
                v,equal=GUARDS[pc]
                dest=[target(args) if ((value==v)==equal) else pc+4]
        else:
            dest=[pc+4]
        edges[pc]=tuple(dict.fromkeys(dest))
    return edges,unresolved

def reachable(edges,start):
    seen={start:None};q=deque([start])
    exits=set()
    while q:
        pc=q.popleft()
        if pc not in edges:
            exits.add(pc);continue
        for nxt in edges[pc]:
            if nxt not in seen:
                seen[nxt]=pc;q.append(nxt)
    return seen,sorted(exits)

def path_to(seen,pc):
    path=[]
    while pc is not None:
        path.append(pc);pc=seen[pc]
    return path[::-1]

def audit_battle(save,battle):
    w,=[w for w in save["windows"] if w["rva"]==ROOT]
    if w["sha256"]!=HASH or battle["matched"]!=EXPECTED_BOUNDARIES:
        raise ValueError("original battle evidence drift")
    ops={i["site"]:(i["operation"],i["operands"]) for i in w["operands"]}
    calls={i["site"]:i["target"] for i in w["direct_calls"]}
    for pc,(callee,value) in WRITES.items():
        expect=("mov",f"w1, #{value}" if value else "w1, wzr")
        if calls.get(pc)!=callee or ops.get(ARG_SITES[pc])!=expect:
            raise ValueError(f"write-site anchor drift: {pc}")
    tables={t["address"]:t for t in battle["tables"]}
    results=[]
    for v in VALUES:
        edges,unknown=graph(ops,tables,v)
        seen,exits=reachable(edges,ROOT)
        results.append(dict(result=v,reachable_write_sites=[
            dict(site=pc,callee=WRITES[pc][0],observed_argument=WRITES[pc][1],
                 witness=path_to(seen,pc)) for pc in WRITES if pc in seen],
            unresolved_indirects=[pc for pc in unknown if pc in seen],
            window_exits=exits))
    return dict(write_sites=[dict(site=pc,callee=c,observed_w1=v) for pc,(c,v) in WRITES.items()],
                result_paths=results,conditional_overapproximation=True,
                complete_result_state_mapping_verified=False)

OWNER=re.compile(r"enc.?sv.?data|encount.?save|mvpoke|movepoke|roam",re.I)
SERIAL=re.compile(r"save|load|serializ|deserializ|read|write|pack|unpack|copy|import|export|encrypt|decrypt",re.I)

def replay_write_arguments(nso, save):
    """Original argument assignment and bounded call approach, not callee execution."""
    from bdsp_native_rng_replay import execute
    w, = [w for w in save["windows"] if w["rva"] == ROOT]
    code = nso.read(ROOT, w["window_bytes"])
    if hashlib.sha256(code).hexdigest() != HASH:
        raise ValueError("battle window drift")
    from bdsp_roaming_record_layout import call_live_ins
    rows = []
    for pc, (callee, expected) in WRITES.items():
        start = ARG_SITES[pc]
        live_ins, operands = call_live_ins(w, start, pc)
        for sentinel in (0, 0xffffffff, 0x1122334455667788):
            kwargs = dict(capture_registers=("x1",), instruction_budget=32)
            local, _ = execute({ROOT:code}, start, bytes(512), (0,sentinel,0),
                               stop_before=start+4, **kwargs)
            if local["status"] != "reached_boundary" or local["captured_registers"]["x1"] != expected:
                raise ValueError("original argument assignment mismatch")
            approach, _ = execute({ROOT:code}, start, bytes(512), (0,sentinel,0),
                                  stop_before=pc, extra_registers=live_ins, **kwargs)
            reached = approach["status"] == "reached_boundary" and approach["boundary_rva"] == pc
            rows.append(dict(site=pc, argument_site=start, callee=callee, input_w1=sentinel,
                expected_w1=expected, local_assignment_verified=True,
                synthetic_live_ins=live_ins, approach_operands=operands,
                approach_status=approach["status"], call_boundary_reached=reached,
                call_argument_verified=reached and approach["captured_registers"]["x1"] == expected,
                observed_x1=approach["captured_registers"]["x1"]))
    return dict(cases=rows, assignment_matches=len(rows),
                call_boundary_matches=sum(r["call_argument_verified"] for r in rows),
                expected=len(rows), callee_execution_verified=False)

def inventory(nso, names, module, save):
    if set(names)!=set(range(1,module["method_count"]+1)):
        raise ValueError("method RID coverage")
    entries=defaultdict(list)
    for rid,m in names.items():
        ptr=nso.ptr(module["method_table_rva"]+8*(rid-1))
        if ptr:
            if not nso.in_text(ptr):
                raise ValueError("nontext method")
            entries[ptr].append(m)
    owners={t["type_name"] for t in save["metadata_field_candidates"] if OWNER.search(t["type_name"])}
    owners.add("EncountDataWork")
    candidates={pc:[m for m in ms if (m["type_name"] in owners or OWNER.search(m["type_name"]))
                               and SERIAL.search(m["name"])]
                for pc,ms in entries.items()}
    candidates={pc:ms for pc,ms in candidates.items() if ms}
    if len(candidates)>512:
        raise ValueError("save candidate budget")
    starts=sorted(entries)
    text=nso.segments[0]
    refs=list(direct_refs(text["data"],text["rva"],set(candidates)))
    for r in refs:
        r["owner_candidate"]=owner_of(r["site"],starts,entries)
    return dict(owner_names=sorted(owners),methods=[dict(rva=pc,aliases=ms) for pc,ms in sorted(candidates.items())],
                direct_references=refs,serialized_layout_verified=False,
                actual_save_roundtrip_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    from bdsp_native_call_windows import all_method_names
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("save","battle","lifecycle","mapping","output"):
        p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    read=lambda f:json.loads(f.read_text(encoding="utf-8"))
    save,battle,life=read(a.save),read(a.battle),read(a.lifecycle)
    paths=audit_battle(save,battle)
    raw,_=fetch("metadata");nso=NSO(load(None));nso.dynamic()
    module,=read(a.mapping)["candidates"]
    inv=inventory(nso,all_method_names(raw,bind(raw)),module,save)
    argument_replay=replay_write_arguments(nso,save)
    result=dict(schema="BDSP.RoamingPersistenceAudit.V1",battle=paths,save=inv,
                argument_replay=argument_replay,
                enum_bindings=life["enum_bindings"],runtime_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(write_sites=paths["write_sites"],
        result_candidates=[dict(result=r["result"],sites=[w["site"] for w in r["reachable_write_sites"]],
                                unresolved_indirects=r["unresolved_indirects"]) for r in paths["result_paths"]],
        argument_replay=argument_replay,
        save_methods=inv["methods"],save_references=inv["direct_references"],
        save_field_types=[t for t in save["metadata_field_candidates"] if OWNER.search(t["type_name"])],
        save_method_candidates=len(inv["methods"]),save_direct_references=len(inv["direct_references"]),
        serialized_layout_verified=False,runtime_verified=False),sort_keys=True),flush=True)

if __name__=="__main__":
    main()
