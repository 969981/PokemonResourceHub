"""Compose original seed initialization and fixed-personal-random fragments.

The high-word cases are diagnostic synthetic inputs, not valid game saves.
The final Accessor field storage and full generator remain separate proofs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,execute,checked_windows
from bdsp_native_seeded_rng import NativeSeededRng,seed_state,SEED_START,SEED_END
from bdsp_native_identity_replay import FIX,RAW,START,END,MASK32,MASK64

CANONICAL=(0,1,2,0x12345678,0x7ffffffe,0x7fffffff,0x80000000,0xfffffffe,MASK32)
DIAGNOSTIC=(0x100000000,0x100000001,0x1122334455667788,0x8000000000000000,0xffffffff00000000,MASK64-1,MASK64)
WRAPPER=256
INNER=320

def vectors():
    for seed in CANONICAL:
        for tid in (0,MASK64):
            yield seed,tid,True
    for seed in DIAGNOSTIC:
        for tid in (0,MASK64):
            yield seed,tid,False

def reference(seed,tid):
    rng=NativeSeededRng(seed)
    personal=rng.next_uint() if seed==MASK64 else seed
    trainer=rng.next_uint() if tid==MASK64 else tid
    return dict(personal=personal,trainer=trainer,draws=int(seed==MASK64)+int(tid==MASK64),
        state=(rng.s0,rng.s1))

def replay(windows):
    cases=[]
    for seed,tid,canonical in vectors():
        obj=bytearray([0xa5])*512
        struct.pack_into("<Q",obj,32,seed)
        struct.pack_into("<Q",obj,48,tid)
        struct.pack_into("<Q",obj,WRAPPER+16,OBJ+INNER)
        initialized,after=execute(windows,SEED_START,bytes(obj),(0,0,0),
            extra_registers={"x19":OBJ+INNER,"x20":seed},stop_before=SEED_END)
        if initialized["status"]!="reached_boundary" or initialized["boundary_rva"]!=SEED_END or struct.unpack_from("<QQ",after,INNER+32)!=seed_state(seed):
            raise ValueError(f"original seed initialization mismatch {seed:#x}")
        if after[:INNER]!=bytes(obj[:INNER]):
            raise ValueError("constructor tail modified unrelated fields")
        r,out=execute(windows,START,after,(0,0,0),extra_registers={"x19":OBJ,"x20":OBJ+WRAPPER},
            stop_before=END,trace_sites=(RAW,33896696,33896732))
        if r["status"]!="reached_boundary" or r["boundary_rva"]!=END:
            raise ValueError(f"original identity fragment failed {seed:#x}: {r['status']}")
        actual=dict(personal=struct.unpack_from("<Q",out,32)[0],
            trainer=struct.unpack_from("<Q",out,48)[0],
            draws=sum(t["site"]==RAW for t in r["selected_trace"]),
            state=struct.unpack_from("<QQ",out,INNER+32))
        want=reference(seed,tid)
        # Canonical fixed values and the original all-ones sentinel must
        # agree. Other high-word patterns are recorded, never normalized.
        if (canonical or seed==MASK64) and actual!=want:
            raise ValueError(f"original identity mismatch {seed:#x}/{tid:#x}: {actual}")
        permitted=set(range(32,40))|set(range(48,56))|set(range(INNER+32,INNER+48))
        if any(a!=b and i not in permitted for i,(a,b) in enumerate(zip(after,out))):
            raise ValueError("identity fragment wrote outside target fields")
        cases.append(dict(seed_hex=f"{seed:016x}",input_tid=f"{tid:016x}",
            canonical_uint32=canonical,actual=actual,expected=want,matched=actual==want,
            native_initialization_verified=True,identity_boundary_verified=True))
    return dict(schema="BDSP.RoamingSeedConsumer.V1",cases=cases,
        canonical_matches=sum(c["canonical_uint32"] and c["matched"] for c in cases),
        diagnostic_matches=sum(not c["canonical_uint32"] and c["matched"] for c in cases),
        native_initialization_matches=len(cases),local_executions=2*len(cases),
        full_generator_verified=False,final_accessor_storage_verified=False,
        stored_seed_to_ec_verified=False,actual_save_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rng",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();nso=NSO(load(None));nso.dynamic()
    report=json.loads(a.rng.read_text());windows=checked_windows(nso,report)
    raw,=[r for r in report["rng_primitives"] if r["rva"]==RAW]
    for rva,row in ((FIX,report["iv_region"]),(RAW,raw)):
        code=nso.read(rva,row["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=row["sha256"]:raise ValueError("original window hash drift")
        windows[rva]=code
    result=replay(windows)
    if result["canonical_matches"]!=18 or result["native_initialization_matches"]!=32:
        raise ValueError("coverage drift")
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
