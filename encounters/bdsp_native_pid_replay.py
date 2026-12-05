"""Strict native identity/PID replay under explicit initialized metadata model.

No external calls are stubbed. Correction paths stop at the original assertion
callsite and capture the computed PID plus assertion argument; unmodified paths
must return normally. The metadata model is not proof of IL2CPP initialization.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from bdsp_native_rng_replay import OBJ,execute,checked_windows
from bdsp_native_seeded_rng import NativeSeededRng
from bdsp_native_identity_replay import (FIX,RAW,RARE,NORMAL,FORCE_RARE,
    MASK64,MASK32,START,shiny_xor,predicate_vectors,audit_helpers)

PID_NORMAL=0x1ffffffff
PID_RARE=0x2ffffffff
PID_RANDOM=0x3ffffffff
PID_END=33897224
NORMAL_ASSERT=38459736
RARE_ASSERT=38460104
META_CELL=0x4bd0ac0
META_FLAGS=0x4cc258e
META_SLOT=512
META_CLASS=640

def initialized_metadata(obj):
    # The pinned instructions read a metadata pointer slot, then a class
    # pointer; class+0x12f bit 1 is clear on the no-init branch.
    struct.pack_into("<Q",obj,META_SLOT,OBJ+META_CLASS)
    return {META_CELL:struct.pack("<Q",OBJ+META_SLOT),META_FLAGS:b"\x01\x01\x01"}

def correct_normal(tid,pid):
    return pid^0x10000000 if shiny_xor(tid,pid)<16 else pid

def correct_rare(tid,pid):
    if shiny_xor(tid,pid)<16:return pid
    lo=pid&0xffff
    hi=((tid>>16)^tid^lo)&0xffff
    return (hi<<16)|lo

def identity_reference(rng,ec,tid,pid,count):
    if ec==MASK64:ec=rng.next_uint()
    if tid==MASK64:tid=rng.next_uint()
    draws=[]
    if pid==PID_RANDOM:
        for _ in range(count):
            pid=rng.next_uint();draws.append(pid)
            if shiny_xor(tid,pid)<16:break
    elif pid in (PID_NORMAL,PID_RARE):
        raw=rng.next_uint();draws.append(raw)
        pid=(correct_normal if pid==PID_NORMAL else correct_rare)(tid,raw)
    return ec,tid,pid,draws

def helper_replay(windows):
    rows=[]
    for tid,pid in predicate_vectors():
        obj=bytearray(1024);extra=initialized_metadata(obj)
        r,_=execute(windows,RARE,bytes(obj),(tid,pid,0),extra_data=extra)
        expected=int(shiny_xor(tid,pid)<16)
        rows.append(dict(kind="predicate",tid=tid,pid=pid,status=r["status"],
            expected=expected,actual=r["return_u32"],
            matched=r["status"]=="returned" and r["return_u32"]==expected))
        for target,assert_site,ref,kind in ((NORMAL,NORMAL_ASSERT,correct_normal,"normal"),
                (FORCE_RARE,RARE_ASSERT,correct_rare,"rare")):
            expected=ref(tid,pid)
            r,_=execute(windows,target,bytes(obj),(tid,pid,0),extra_data=extra,
                stop_before=assert_site,capture_registers=("x19",))
            changed=expected!=pid
            if changed:
                actual=r["captured_registers"]["x19"]&MASK32
                ok=r["status"]=="reached_boundary" and r["boundary_rva"]==assert_site and r["return_u32"]==1
            else:
                actual=r["return_u32"];ok=r["status"]=="returned"
            rows.append(dict(kind=kind,tid=tid,pid=pid,input_xor=shiny_xor(tid,pid),
                expected=expected,actual=actual,status=r["status"],assertion_argument=r["return_u32"] if changed else None,
                output_xor=shiny_xor(tid,actual),matched=ok and actual==expected))
    return rows

def identity_replay(windows):
    rows=[]
    # Include a crafted TID for a first-draw shiny and second-draw shiny.
    # The synthetic TID is a test input, not a claimed original encounter.
    for seed in (0,1,2,0x12345678,MASK64):
        probe=NativeSeededRng(seed);first=probe.next_uint();second=probe.next_uint()
        for ec,tid in ((MASK64,MASK64),(0x12345678,0x89abcdef),(0,first),(0,second)):
            for pid,count in ((0x12345678,0),(PID_RANDOM,0),(PID_RANDOM,1),(PID_RANDOM,2),(PID_RANDOM,4),(PID_RANDOM,255)):
                rng=NativeSeededRng(seed);ref_rng=NativeSeededRng(seed)
                expected=identity_reference(ref_rng,ec,tid,pid,count)
                obj=bytearray(1024);extra=initialized_metadata(obj)
                for offset,value in ((32,ec),(40,pid),(48,tid),(272,OBJ+320)):
                    struct.pack_into("<Q",obj,offset,value)
                struct.pack_into("<B",obj,69,count)
                struct.pack_into("<QQ",obj,352,rng.s0,rng.s1)
                r,after=execute(windows,START,bytes(obj),(0,0,0),
                    extra_registers={"x19":OBJ,"x20":OBJ+256},stop_before=PID_END,
                    extra_data=extra,trace_sites=(RAW,33896864,RARE),instruction_budget=32768)
                actual=tuple(struct.unpack_from("<Q",after,k)[0] for k in (32,48,40))
                state=struct.unpack_from("<QQ",after,352)
                calls=sum(t["site"]==RAW for t in r["selected_trace"])
                expected_calls=int(ec==MASK64)+int(tid==MASK64)+len(expected[3])
                ok=(r["status"]=="reached_boundary" and actual==expected[:3] and
                    state==(ref_rng.s0,ref_rng.s1) and calls==expected_calls)
                rows.append(dict(seed=hex(seed),input_ec=hex(ec),input_id=hex(tid),input_pid=hex(pid),
                    count=count,expected=[hex(v) for v in expected[:3]],actual=[hex(v) for v in actual],
                    expected_calls=expected_calls,actual_calls=calls,pid_draws=len(expected[3]),
                    early_shiny_stop=pid==PID_RANDOM and 0<len(expected[3])<count,
                    state_match=state==(ref_rng.s0,ref_rng.s1),status=r["status"],last_rva=r["last_rva"],matched=ok))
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
    for rva,row in ((FIX,report["iv_region"]),(RAW,raw_window)):
        code=nso.read(rva,row["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=row["sha256"]:raise ValueError("window identity drift")
        windows[rva]=code
    helpers,evidence=audit_helpers(nso,raw,json.loads(a.mapping.read_text(encoding="utf-8")))
    windows.update(helpers)
    helpers_rows=helper_replay(windows);identity=identity_replay(windows)
    result=dict(helper_samples=helpers_rows,identity_samples=identity,
        helper_matches=sum(r["matched"] for r in helpers_rows),identity_matches=sum(r["matched"] for r in identity),
        helper_expected=120,identity_expected=120,
        early_shiny_matches=sum(r["matched"] and r["early_shiny_stop"] for r in identity),
        synthetic_initialized_metadata=True,correction_assertion_boundary_only=True,
        full_constructor_verified=False,full_generator_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ("helper_samples","identity_samples")}|
        {"helper_failures":[r for r in helpers_rows if not r["matched"]][:5],
         "identity_failures":[r for r in identity if not r["matched"]][:5]},sort_keys=True),flush=True)
    if result["helper_matches"]!=120 or result["identity_matches"]!=120 or not result["early_shiny_matches"]:
        raise ValueError("native identity/shiny differential not accepted")
if __name__=="__main__":main()
