"""Native nature subregion differential and remaining attribute helper audit."""
import argparse
from bisect import bisect_right
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import struct

from bdsp_native_rng_replay import OBJ,BOUNDED,execute,checked_windows
from bdsp_native_seeded_rng import NativeSeededRng
from bdsp_native_iv_replay import FIX,WRAPPER,INNER
NATURE_START=33898608
NATURE_END=33898680
FIXED_END=33898620
HELPERS={33900768:"GetSexAtRandomInPersonalDistribution",38460880:"GetCorrectSexInPersonalData",
         33901056:"GetSizePersonalValue",38461936:"GetTokuseiNo"}
def nature_reference(rng,value):
    if not -1<=value<=24:raise ValueError("nature must be -1 or 0..24")
    return (rng.get_rand(25),[25]) if value==-1 else (value,[])

def nature_replay(windows):
    rows=[]
    for seed in (0,1,2,3,4,5,0x12345678,0xffffffffffffffff):
        for value in range(-1,25):
            rng=NativeSeededRng(seed);ref=NativeSeededRng(seed)
            expected,bounds=nature_reference(ref,value)
            obj=bytearray(512)
            struct.pack_into("<h",obj,66,value)
            struct.pack_into("<Q",obj,WRAPPER+16,OBJ+INNER)
            struct.pack_into("<QQ",obj,INNER+32,rng.s0,rng.s1)
            r,after=execute(windows,NATURE_START,bytes(obj),(0,0,0),
                extra_registers={"x19":OBJ,"x20":OBJ+WRAPPER},
                stop_before=(NATURE_END,FIXED_END),trace_sites=(BOUNDED,))
            actual=struct.unpack_from("<h",after,66)[0]
            state=struct.unpack_from("<QQ",after,INNER+32)
            actual_bounds=[t["x1"]&0xffffffff for t in r["selected_trace"]]
            ok=(r["status"]=="reached_boundary" and r["boundary_rva"]==(NATURE_END if value==-1 else FIXED_END)
                and actual==expected and state==(ref.s0,ref.s1) and bounds==actual_bounds)
            rows.append(dict(seed=hex(seed),input_nature=value,expected=expected,actual=actual,
                expected_bounds=bounds,actual_bounds=actual_bounds,expected_state=[hex(ref.s0),hex(ref.s1)],
                actual_state=list(map(hex,state)),status=r["status"],boundary_rva=r["boundary_rva"],matched=ok))
    return rows

def audit_helpers(nso,raw,mapping,helper_names=None):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    from bdsp_metadata_images import bind
    from bdsp_native_call_windows import all_method_names
    from bdsp_roaming_signature_audit import signature
    meta=bind(raw);module,=mapping["candidates"]
    names=all_method_names(raw,meta)
    if set(names)!=set(range(1,module["method_count"]+1)):raise ValueError("method coverage")
    targets=defaultdict(list)
    for rid,m in names.items():
        ptr=nso.ptr(module["method_table_rva"]+8*(rid-1))
        if ptr:targets[ptr].append(m)
    starts=sorted(targets);md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    evidence=[];windows={}
    for rva,name in (HELPERS if helper_names is None else helper_names).items():
        aliases=targets.get(rva,[])
        if not any(m["name"]==name for m in aliases):raise ValueError("attribute helper identity drift")
        end=starts[bisect_right(starts,rva)]
        size=min(end-rva,4096);code=nso.read(rva,size);ins=list(md.disasm(code,rva))
        if len(ins)*4!=size:raise ValueError("attribute helper decode incomplete")
        calls=[dict(site=i.address,target=i.operands[0].imm,
            aliases=[m["type_name"]+"."+m["name"] for m in targets.get(i.operands[0].imm,[])])
            for i in ins if i.mnemonic=="bl"]
        evidence.append(dict(rva=rva,name=name,sha256=hashlib.sha256(code).hexdigest(),window_bytes=size,
            aliases=[signature(raw,m) for m in aliases],calls=calls,
            operands=[dict(site=i.address,operation=i.mnemonic,operands=i.op_str) for i in ins]))
        windows[rva]=code
    return windows,evidence

def size_probe(windows):
    rows=[]
    for seed in (0,1,2,0x12345678):
        for value in (0,1,127,255,256,65535):
            rng=NativeSeededRng(seed);obj=bytearray(512)
            struct.pack_into("<Q",obj,WRAPPER+16,OBJ+INNER)
            struct.pack_into("<QQ",obj,INNER+32,rng.s0,rng.s1)
            r,after=execute(windows,33901056,bytes(obj),(value,OBJ+WRAPPER,0),
                trace_sites=(BOUNDED,))
            state=struct.unpack_from("<QQ",after,INNER+32)
            rows.append(dict(seed=hex(seed),input=value,status=r["status"],output=r["return_u32"],
                bounds=[t["x1"]&0xffffffff for t in r["selected_trace"]],state=list(map(hex,state)),
                last_rva=r["last_rva"]))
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
    iv=report["iv_region"];code=nso.read(FIX,iv["window_bytes"])
    if hashlib.sha256(code).hexdigest()!=iv["sha256"]:raise ValueError("FixInitSpec hash mismatch")
    windows[FIX]=code
    helpers,evidence=audit_helpers(nso,raw,json.loads(a.mapping.read_text(encoding="utf-8")))
    windows.update(helpers)
    rows=nature_replay(windows);size=size_probe(windows)
    result=dict(nature_samples=rows,nature_expected=208,nature_matches=sum(r["matched"] for r in rows),
        helper_evidence=evidence,size_samples=size,size_returned=sum(r["status"]=="returned" for r in size),
        size_semantics_verified=False,gender_verified=False,full_generator_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ("nature_samples",)}|
        {"nature_failures":[r for r in rows if not r["matched"]][:5]},sort_keys=True),flush=True)
    if result["nature_matches"]!=208:raise ValueError("native nature differential not accepted")
if __name__=="__main__":main()
