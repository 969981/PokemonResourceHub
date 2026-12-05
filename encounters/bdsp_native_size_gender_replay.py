"""Strict differential for native size dispatch and gender ratio arithmetic.

Gender is tested after the original PersonalData lookup; synthetic ratio is
passed in W0 at the verified boundary. No PersonalData lookup is stubbed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,BOUNDED,execute,checked_windows
from bdsp_native_seeded_rng import NativeSeededRng
from bdsp_native_traits_replay import audit_helpers
from bdsp_native_iv_replay import WRAPPER,INNER

SIZE=33901056
TABLE=0x3d5d260
BRANCH_BASE=33901128
SEX=33900768
SEX_START=33900892
SIZE_BRANCHES={33901128:([129,128],0),33901212:([16],0),
    33901244:([32],16),33901280:([160],48),33901316:([32],208),33901352:([16],240)}
SEX_EXITS={33900920:2,33900936:1,33900932:2,33900952:1,33901004:None}
# zero ratio branches to the return instruction, preserving w0=0.
SEX_ZERO_EXIT=33900920
def gender_reference(rng,ratio):
    if not 0<=ratio<=255:raise ValueError("invalid ratio")
    if ratio in (0,254,255):return {0:0,254:1,255:2}[ratio],[]
    return int(rng.get_rand(253)+1<ratio),[253]

def size_reference(rng,value,dispatch):
    if not 0<=value<=65535:raise ValueError("size input out of range")
    signed=value if value<32768 else value-65536
    if signed<256:return value,[]
    if value not in dispatch:raise ValueError("unsupported size sentinel")
    bounds,offset=dispatch[value]
    return offset+sum(rng.get_rand(b) for b in bounds),list(bounds)

def size_dispatch(table):
    if len(table)!=6:raise ValueError("size table length")
    targets=[BRANCH_BASE+4*v for v in table]
    if set(targets)!=set(SIZE_BRANCHES):raise ValueError("size dispatch drift")
    return {256+i:SIZE_BRANCHES[t] for i,t in enumerate(targets)},targets

def rng_object(seed):
    rng=NativeSeededRng(seed);obj=bytearray(512)
    struct.pack_into("<Q",obj,WRAPPER+16,OBJ+INNER)
    struct.pack_into("<QQ",obj,INNER+32,rng.s0,rng.s1)
    return bytes(obj)

def state_from(after):
    return struct.unpack_from("<QQ",after,INNER+32)

def bounds_from(r):
    return [t["x1"]&0xffffffff for t in r["selected_trace"]]

def size_replay(windows,table,dispatch):
    rows=[]
    for seed in (0,1,2,3,4,5,0x12345678,0xffffffffffffffff):
        for value in (0,1,127,255,256,257,258,259,260,261,32768,65535):
            rng=NativeSeededRng(seed)
            expected,bounds=size_reference(rng,value,dispatch)
            r,after=execute(windows,SIZE,rng_object(seed),(value,OBJ+WRAPPER,0),
                extra_data={TABLE:table},trace_sites=(BOUNDED,))
            actual=r["return_u32"]&0xffff;state=state_from(after);seen=bounds_from(r)
            rows.append(dict(seed=hex(seed),input=value,expected=expected,actual=actual,
                expected_bounds=bounds,actual_bounds=seen,status=r["status"],
                state_match=state==(rng.s0,rng.s1),matched=r["status"]=="returned" and
                expected==actual and bounds==seen and state==(rng.s0,rng.s1)))
    return rows

def gender_replay(windows):
    # Begin after GetParam(20) returned the ratio. Stop before the original
    # epilogue (no synthetic stack frame), observing W0 after the result is set.
    rows=[]
    for seed in (0,1,2,0x12345678):
        for ratio in range(256):
            rng=NativeSeededRng(seed);expected,bounds=gender_reference(rng,ratio)
            r,after=execute(windows,SEX_START,rng_object(seed),(ratio,0,0),
                extra_registers={"x19":OBJ+WRAPPER},
                stop_before=(33900920,33900940,33901004),trace_sites=(BOUNDED,))
            actual=r["return_u32"];state=state_from(after);seen=bounds_from(r)
            rows.append(dict(seed=hex(seed),ratio=ratio,expected=expected,actual=actual,
                expected_bounds=bounds,actual_bounds=seen,status=r["status"],boundary=r["boundary_rva"],
                state_match=state==(rng.s0,rng.s1),matched=r["status"]=="reached_boundary" and
                expected==actual and bounds==seen and state==(rng.s0,rng.s1)))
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
    nso=NSO(load(root));nso.dynamic();raw,_=fetch("metadata",root)
    report=json.loads(a.rng.read_text(encoding="utf-8"))
    windows=checked_windows(nso,report)
    helpers,evidence=audit_helpers(nso,raw,json.loads(a.mapping.read_text(encoding="utf-8")))
    windows.update(helpers)
    table=nso.read(TABLE,6);dispatch,targets=size_dispatch(table)
    sizes=size_replay(windows,table,dispatch);sex=gender_replay(windows)
    result=dict(size_table_rva=TABLE,size_table_sha256=hashlib.sha256(table).hexdigest(),
        size_targets=targets,size_dispatch=dispatch,size_samples=sizes,gender_samples=sex,
        size_matches=sum(r["matched"] for r in sizes),size_expected=96,
        gender_matches=sum(r["matched"] for r in sex),gender_expected=1024,
        gender_lookup_verified=False,unseeded_verified=False,full_generator_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ("size_samples","gender_samples")}|
        {"size_failures":[r for r in sizes if not r["matched"]][:5],
        "gender_failures":[r for r in sex if not r["matched"]][:5]},sort_keys=True),flush=True)
    if result["size_matches"]!=96 or result["gender_matches"]!=1024:
        raise ValueError("native size/gender differential not accepted")
if __name__=="__main__":main()
