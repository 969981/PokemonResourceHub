"""Trace the saved UInt64 seed into InitialSpec and downstream original fields."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,execute
from bdsp_versioned_save_reference import reaching_defs
from bdsp_save_payload_callers import trace_origin,describe_type

ROOT=46389568
STORES=(46389740,46389744)
GETTER=33859216
SETTER=32541536
MASK=(1<<64)-1
VECTORS=(0,1,0xffffffff,0x100000000,0x1122334455667788,0x8000000000000000,MASK)

def expected_payload(seed):
    if type(seed) is not int or not 0<=seed<=MASK:raise ValueError("UInt64 required")
    out=bytearray([0xa5])*128
    struct.pack_into("<Q",out,16,seed);struct.pack_into("<Q",out,32,seed)
    return bytes(out)

def load_window(nso,row):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    root=row["rva"];data=nso.read(root,row["window_bytes"])
    if hashlib.sha256(data).hexdigest()!=row["sha256"]:raise ValueError("window identity drift")
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    ins=list(md.disasm(data,root))
    return data,ins

def origins(ins,root,sites,regs,calls):
    cache={};ops={i.address:(i.mnemonic,i.op_str) for i in ins}
    def defs(reg,site):
        if reg not in cache:cache[reg]=reaching_defs(ins,root,reg)
        return cache[reg].get(site)
    return [dict(site=site,origins={r:trace_origin(ops,defs,calls,r,site) for r in regs}) for site in sites]

def unique_entry(node):
    alts=node.get("alternatives",[])
    if len(alts)!=1:return None
    a=alts[0]
    if a["status"]=="entry_live_in":return node["register"]
    if a["status"]=="register_copy":return unique_entry(a["source"])
    return None

def audit(nso,raw,meta,report,fields):
    reg,=fields["field_offset_candidates"]
    relevant={f["name"]:f for f in reg["fields"] if f["name"] in ("randomSeed","personalRnd")}
    if {k:v["offset_candidate"] for k,v in relevant.items()}!={"randomSeed":16,"personalRnd":32}:
        raise ValueError("InitialSpec seed layout drift")
    types={k:describe_type(nso,raw,meta,reg,v["type_index"]) for k,v in relevant.items()}
    chain=report["fix_parameter_chain"]
    arg=chain["signature"]["parameters"][6]
    if arg["name"]!="random" or not chain["signature"]["is_static"]:raise ValueError("random parameter drift")
    arg_type=describe_type(nso,raw,meta,reg,arg["type_index"])
    if any(t["kind"]!=11 or t["byref"] for t in [arg_type,*types.values()]):raise ValueError("seed type drift")
    if len(chain["callers"])!=2 or any(c["seed_record_offset"]!=4 or c["seed_width"]!=8 or c["seed_argument_ordinal"]!=6 for c in chain["callers"]):raise ValueError("caller seed anchors")
    windows={w["rva"]:w for w in report["windows"]}
    w=windows[ROOT];data,ins=load_window(nso,w)
    ops={i.address:(i.mnemonic,i.op_str) for i in ins}
    if [ops.get(s) for s in STORES]!=[("str","x22, [x26, #0x20]"),("str","x22, [x26, #0x10]")]:raise ValueError("seed stores drift")
    calls={c["site"]:[c] for c in w["direct_calls"]}
    provenance=origins(ins,ROOT,STORES,("x22","x26"),calls)
    cases=[]
    for seed in VECTORS:
        result,after=execute({ROOT:data},STORES[0],bytes([0xa5])*128,(0,0,0),
            extra_registers={"x22":seed,"x26":OBJ},stop_before=STORES[-1]+4)
        if result["status"]!="reached_boundary" or after!=expected_payload(seed):
            raise ValueError("original seed dual store mismatch")
        cases.append(dict(seed_hex=f"{seed:016x}",randomSeed=after[16:24].hex(),personalRnd=after[32:40].hex()))
    downstream=[]
    for row in fields["windows"]:
        downstream.append(dict(root=row["rva"],seed_accesses=[a for a in row["accesses"] if a["offset"] in (16,32)],
            seed_calls=[c for c in row["calls"] if any(isinstance(v,(tuple,list)) and len(v)>=3 and v[0]=="field_read" and v[2] in (16,32) for v in c["register_origins"].values())]))
    producer=[]
    for root in (SETTER,GETTER,32542000,32542224):
        row=windows[root];_,ii=load_window(nso,row)
        producer.append(dict(root=root,aliases=row["aliases"],instructions=[dict(site=i.address,operation=i.mnemonic,operands=i.op_str) for i in ii],
            direct_calls=row["direct_calls"]))
    return dict(schema="BDSP.RoamingSeedBridge.V1",field_types=types,argument_type=arg_type,
        caller_anchors=chain["callers"],store_origins=provenance,
        seed_entry_x6_supported=all(unique_entry(r["origins"]["x22"])=="x6" for r in provenance),
        dual_store_replays=cases,downstream=downstream,producer_windows=producer,
        stored_seed_to_ec_verified=False,full_runtime_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("save","fields","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");nso=NSO(load(None));nso.dynamic()
    result=audit(nso,raw,bind(raw),read(a.save),read(a.fields))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
