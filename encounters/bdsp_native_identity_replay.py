"""Native EC/ID and shiny helper evidence; exploratory, not a full generator."""
import argparse
from bisect import bisect_right
import hashlib
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,execute,checked_windows
from bdsp_native_seeded_rng import NativeSeededRng

FIX=33896384
RAW=38405152
RARE=38459280
NORMAL=38459456
FORCE_RARE=38459808
START=33896660
END=33896788
MASK32=0xffffffff
MASK64=0xffffffffffffffff
HELPERS={RARE:"IsRareColor",NORMAL:"CorrectColorRndForNormal",FORCE_RARE:"CorrectColorRndForRare"}

def shiny_xor(tid,pid):
    return ((tid>>16)^tid^(pid>>16)^pid)&0xffff

def classify_predicate(rows):
    # Require complete returns, canonical booleans and both outcomes.
    if not rows or any(r["status"]!="returned" or r["actual"] not in (0,1) for r in rows):
        return []
    if {r["actual"] for r in rows}!={0,1}:return []
    return [limit for limit in (8,16,32) if all(r["actual"]==int(shiny_xor(r["tid"],r["pid"])<limit) for r in rows)]

def predicate_vectors():
    rows=[]
    for tid in (0,0x12345678,0xffffffff,0x80120034):
        for sx in (0,1,7,8,15,16,31,32,255,65535):
            low=0xa521
            high=((tid>>16)^tid^low^sx)&0xffff
            rows.append((tid,(high<<16)|low))
    return rows

def audit_helpers(nso,raw,mapping):
    from collections import defaultdict
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    from bdsp_metadata_images import bind
    from bdsp_native_call_windows import all_method_names
    meta=bind(raw);module,=mapping["candidates"]
    names=all_method_names(raw,meta)
    if set(names)!=set(range(1,module["method_count"]+1)):
        raise ValueError("method coverage")
    targets=defaultdict(list)
    for rid,m in names.items():
        ptr=nso.ptr(module["method_table_rva"]+8*(rid-1))
        if ptr:targets[ptr].append(m)
    starts=sorted(targets)
    windows={};evidence=[]
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    from bdsp_roaming_signature_audit import signature
    for rva,name in HELPERS.items():
        aliases=targets.get(rva,[])
        if not any(m["type_name"]=="CalcTool" and m["name"]==name for m in aliases):
            raise ValueError("shiny helper identity drift")
        end=starts[bisect_right(starts,rva)]
        size=min(end-rva,4096);code=nso.read(rva,size)
        ins=list(md.disasm(code,rva))
        if len(ins)*4!=size:raise ValueError("helper decode incomplete")
        windows[rva]=code
        evidence.append(dict(rva=rva,name=name,sha256=hashlib.sha256(code).hexdigest(),
            aliases=[signature(raw,m) for m in aliases],
            operands=[dict(site=i.address,operation=i.mnemonic,operands=i.op_str) for i in ins]))
    return windows,evidence

def shiny_replay(windows):
    predicates=[];corrections=[]
    for tid,pid in predicate_vectors():
        r,_=execute(windows,RARE,bytes(128),(tid,pid,0))
        predicates.append(dict(tid=tid,pid=pid,xor=shiny_xor(tid,pid),status=r["status"],actual=r["return_u32"]))
        for target in (NORMAL,FORCE_RARE):
            r,_=execute(windows,target,bytes(128),(tid,pid,0))
            result=r["return_u32"]
            corrections.append(dict(target=target,tid=tid,pid=pid,input_xor=shiny_xor(tid,pid),
                output=result,output_xor=shiny_xor(tid,result),status=r["status"],
                last_rva=r["last_rva"]))
    return dict(predicates=predicates,threshold_candidates=classify_predicate(predicates),corrections=corrections)

def ec_id_replay(windows):
    # Explicit native subregion live-ins from the accepted IV and field reports:
    # x19 = pFixSpec, x20 = initialized RandomGenerator wrapper.
    # No allocator or global RNG stub. The only accepted stop is the rareRnd read.
    rows=[]
    for seed in (0,1,2,0x12345678,MASK64):
        for ec in (MASK64,0,0x12345678):
            for tid in (MASK64,0,0x89abcdef):
                rng=NativeSeededRng(seed)
                obj=bytearray(512)
                struct.pack_into("<Q",obj,32,ec)
                struct.pack_into("<Q",obj,48,tid)
                struct.pack_into("<Q",obj,256+16,OBJ+320)
                struct.pack_into("<QQ",obj,320+32,rng.s0,rng.s1)
                r,after=execute(windows,START,bytes(obj),(0,0,0),
                    extra_registers={"x19":OBJ,"x20":OBJ+256},stop_before=END,
                    trace_sites=(RAW,33896696,33896732))
                ec_out,tid_out=(struct.unpack_from("<Q",after,k)[0] for k in (32,48))
                order=[t["site"] for t in r["selected_trace"] if t["site"]!=RAW]
                calls=sum(t["site"]==RAW for t in r["selected_trace"])
                sequence=[rng.next_uint() for _ in range(calls)]
                actual_state=struct.unpack_from("<QQ",after,352)
                rows.append(dict(seed=hex(seed),input_ec=hex(ec),input_id=hex(tid),
                    output_ec=hex(ec_out),output_id=hex(tid_out),status=r["status"],
                    call_sites=order,raw_calls=calls,raw_sequence=[hex(v) for v in sequence],
                    state_match=actual_state==(rng.s0,rng.s1),last_rva=r["last_rva"]))
    return rows

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rng",type=Path,required=True);p.add_argument("--mapping",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path);g.add_argument("--public-pinned",action="store_true")
    a=p.parse_args();root=a.source.resolve() if a.source else None
    nso=NSO(load(root));nso.dynamic()
    raw,_=fetch("metadata",root)
    report=json.loads(a.rng.read_text(encoding="utf-8"))
    windows=checked_windows(nso,report)
    raw_window,=[r for r in report["rng_primitives"] if r["rva"]==RAW]
    iv=report["iv_region"];code=nso.read(FIX,iv["window_bytes"])
    raw_code=nso.read(RAW,raw_window["window_bytes"])
    if hashlib.sha256(code).hexdigest()!=iv["sha256"] or hashlib.sha256(raw_code).hexdigest()!=raw_window["sha256"]:
        raise ValueError("native window hash mismatch")
    windows.update({FIX:code,RAW:raw_code})
    helpers,evidence=audit_helpers(nso,raw,json.loads(a.mapping.read_text(encoding="utf-8")))
    windows.update(helpers)
    shiny=shiny_replay(windows)
    ec_id=ec_id_replay(windows)
    result=dict(helper_evidence=evidence,shiny=shiny,ec_id=ec_id,
        ec_id_boundary_samples=sum(r["status"]=="reached_boundary" for r in ec_id),
        ec_id_state_matches=sum(r["status"]=="reached_boundary" and r["state_match"] for r in ec_id),
        correction_semantics_verified=False,full_generator_verified=False,
        exploratory=True)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
