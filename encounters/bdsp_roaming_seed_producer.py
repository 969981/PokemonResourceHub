"""Pin original seed producer width and inspect personal-random accessor bodies."""
import argparse
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,execute
from bdsp_roaming_seed_bridge import load_window,VECTORS
from bdsp_roaming_save_identity import cross_image_entries,inspect
from bdsp_roaming_signature_audit import signature
from bdsp_save_payload_callers import describe_type

ROOT=32541536
GET=38422640
SET=38438304

def stored_seed(return_value):
    if type(return_value) is not int or not 0<=return_value<1<<64:
        raise ValueError("expected register UInt64")
    return return_value&0xffffffff

def replay(nso,row):
    data,ins=load_window(nso,row)
    ops={i.address:(i.mnemonic,i.op_str) for i in ins}
    expected={32541700:("bl","#0x204a690"),32541704:("ldr","w8, [x23, #0x18]"),
      32541708:("cmp","w21, w8"),32541712:("b.hs","#0x1f08d1c"),
      32541716:("add","x9, x23, x21, lsl #5"),32541720:("mov","w8, w0"),
      32541724:("mov","x0, xzr"),32541728:("stur","x8, [x9, #0x24]")}
    if any(ops.get(k)!=v for k,v in expected.items()):raise ValueError("seed producer anchor drift")
    cases=[]
    for value in VECTORS:
        for slot in (0,1,2,0xffffffff):
            obj=bytearray([0xa5])*128
            struct.pack_into("<I",obj,24,2)
            valid=slot<2;off=36+32*slot if valid else None
            expected=bytearray(obj)
            if valid:struct.pack_into("<Q",expected,off,stored_seed(value))
            result,after=execute({ROOT:data},32541704,bytes(obj),(value,0,0),
                extra_registers={"x23":OBJ,"x21":slot},stop_before=(32541732,32541980))
            if result["status"]!="reached_boundary" or result["boundary_rva"]!=(32541732 if valid else 32541980) or after!=bytes(expected):
                raise ValueError(f"seed producer mismatch {value:#x}/{slot}: {result}")
            cases.append(dict(return_hex=f"{value:016x}",slot=slot,accepted=valid,
                seed=stored_seed(value) if valid else None,other_bytes_preserved=True))
    return cases

def audit(nso,raw,meta,reg,modules,save,bridge):
    if not bridge["seed_entry_x6_supported"] or len(bridge["dual_store_replays"])!=7:
        raise ValueError("seed bridge evidence")
    entries,images,skipped=cross_image_entries(nso,raw,meta,modules)
    if skipped or len(images)!=45:raise ValueError("module coverage")
    targets={33859216:("CoreParam","GetPersonalRnd"),GET:("Accessor","GetPersonalRnd"),SET:("Accessor","SetPersonalRnd")}
    sigs={}
    for pc,(owner,name) in targets.items():
        matches=[a for a in entries[pc] if a["owner"]==owner and a["name"]==name]
        if len(matches)!=1:raise ValueError("accessor identity drift")
        s=signature(raw,matches[0])
        s["return_type"]=describe_type(nso,raw,meta,reg,s["return_type_index"])
        for p in s["parameters"]:p["type"]=describe_type(nso,raw,meta,reg,p["type_index"])
        sigs[pc]=s
    if sigs[33859216]["return_type"]["kind"]!=9:raise ValueError("CoreParam getter not UInt32")
    root,=[w for w in save["windows"] if w["rva"]==ROOT]
    cases=replay(nso,root)
    windows=inspect(nso,entries,targets,limit=2048)
    children={c["target"] for w in windows for c in w["calls"] if c["aliases"] and c["target"] not in targets}
    if len(children)>64:raise ValueError("accessor child budget")
    child_windows=inspect(nso,entries,children,limit=1024) if children else []
    return dict(schema="BDSP.RoamingSeedProducer.V1",cases=cases,valid_store_count=sum(c["accepted"] for c in cases),
        guard_count=sum(not c["accepted"] for c in cases),signatures=sigs,accessor_windows=windows,
        child_windows=child_windows,observed_producer_zero_extends_uint32=True,
        all_seed_writers_verified=False,stored_seed_to_ec_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("save","fields","modules","bridge","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");nso=NSO(load(None));nso.dynamic()
    reg,=read(a.fields)["field_offset_candidates"]
    result=audit(nso,raw,bind(raw),reg,read(a.modules),read(a.save),read(a.bridge))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!="child_windows"}|
        {"child_windows":[dict(root=w["root"],aliases=w["aliases"],instructions=w["instructions"][:40],calls=w["calls"]) for w in result["child_windows"]]},sort_keys=True),flush=True)
if __name__=="__main__":main()
