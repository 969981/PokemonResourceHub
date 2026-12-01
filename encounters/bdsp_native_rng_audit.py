"""Recover bounded IV selection and RNG primitive evidence from pinned BDSP NSO.

The audit records instruction-derived facts, not a guessed executable RNG.
Back edges are structural candidates, not a proof of loop feasibility.
"""
import argparse
from bisect import bisect_right
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_IMM,ARM64_OP_MEM,ARM64_OP_REG
from bdsp_nso_codegen import NSO,load
from bdsp_static_inventory import fetch
from bdsp_metadata_images import bind
from bdsp_native_call_windows import all_method_names
from bdsp_roaming_signature_audit import signature

FIX=33896384
RNG={38405216:("RandomGenerator",".ctor"),38405008:("RandomGenerator","Initialize"),
     38405152:("RandomGenerator","GetRand"),38405168:("RandomGenerator","GetRand"),
     38404256:("Random","GetValue"),38404624:("Random","GetValue")}
IV_START=33897244
IV_END=33898356
def audit_window(ins,named):
    """Record control transfers, indexed memory accesses and immediate operands."""
    branches=[];calls=[];memory=[];immediates=[]
    addresses={i.address for i in ins}
    for i in ins:
        m,ops=i.mnemonic,i.operands
        if m=="bl" and ops and ops[0].type==ARM64_OP_IMM:
            t=ops[0].imm
            calls.append(dict(site=i.address,target=t,aliases=named.get(t,[])))
        elif (m=="b" or m.startswith("b.") or m in ("cbz","cbnz","tbz","tbnz")) and ops and ops[-1].type==ARM64_OP_IMM:
            t=ops[-1].imm
            branches.append(dict(site=i.address,target=t,operation=m,back_edge=t<i.address and t in addresses,
                internal=t in addresses))
        for o in ops:
            if o.type==ARM64_OP_MEM:
                memory.append(dict(site=i.address,operation=m,base=i.reg_name(o.mem.base),
                    index=i.reg_name(o.mem.index) if o.mem.index else None,offset=o.mem.disp,
                    shift=o.shift.value,writeback=i.writeback))
        if not (m=="bl" or m=="b" or m.startswith("b.") or m in ("cbz","cbnz","tbz","tbnz")):
            vals=[o.imm<<o.shift.value for o in ops if o.type==ARM64_OP_IMM]
            if vals:
                immediates.append(dict(site=i.address,operation=m,values=vals))
    return dict(branches=branches,calls=calls,memory=memory,immediates=immediates)

def verify_fields(prior):
    candidates=prior["field_offset_candidates"]
    if len(candidates)!=1:
        raise ValueError("expected unique field offset candidate")
    row=candidates[0]
    offsets={f["name"]:f["offset_candidate"] for f in row["fields"]}
    expected=dict(randomSeed=16,isRandomSeedEnable=24,personalRnd=32,rareRnd=40,id=48,
        monsno=56,formno=60,level=62,sex=64,seikaku=66,tokuseiIndex=68,rareTryCount=69,
        talentPower=72,friendship=80,talentVNum=84,weight=86,height=88)
    if len(offsets)!=22 or row["instance_size_candidate"]!=96 or any(offsets.get(k)!=v for k,v in expected.items()):
        raise ValueError("InitialSpec candidate layout drift")
    return expected

def observed_rng_limits(prior):
    w,=[x for x in prior["windows"] if x["rva"]==FIX]
    rows=[]
    for c in w["calls"]:
        t=c["target"]
        if t not in (38405168,38404624):
            continue
        reg="x1" if t==38405168 else "x0"
        v=c["register_origins"].get(reg)
        if v and v[0]=="imm":
            rows.append(dict(site=c["site"],target=t,bound_argument=v[1]))
    for value in (6,25,32):
        if not any(r["bound_argument"]==value for r in rows):
            raise ValueError("missing expected RNG bound candidate")
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mapping",type=Path,required=True)
    p.add_argument("--fields",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path);g.add_argument("--public-pinned",action="store_true")
    a=p.parse_args();root=a.source.resolve() if a.source else None
    raw,_=fetch("metadata",root);meta=bind(raw);nso=NSO(load(root));nso.dynamic()
    prior=json.loads(a.fields.read_text(encoding="utf-8"))
    offsets=verify_fields(prior);limits=observed_rng_limits(prior)
    module,=json.loads(a.mapping.read_text(encoding="utf-8"))["candidates"]
    names=all_method_names(raw,meta)
    if set(names)!=set(range(1,module["method_count"]+1)):
        raise ValueError("method RID coverage")
    targets=defaultdict(list)
    for rid,m in names.items():
        ptr=nso.ptr(module["method_table_rva"]+8*(rid-1))
        if ptr:
            if not nso.in_text(ptr):raise ValueError("nontext method")
            targets[ptr].append(m)
    named={k:[m["type_name"]+"."+m["name"] for m in v] for k,v in targets.items()}
    starts=sorted(targets);md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    def window(rva):
        i=bisect_right(starts,rva)
        end=starts[i] if i<len(starts) else nso.segments[0]["rva"]+nso.segments[0]["size"]
        size=min(end-rva,4096)
        code=nso.read(rva,size);ins=list(md.disasm(code,rva))
        if not ins or len(ins)*4!=size:raise ValueError("decode coverage")
        return ins,dict(rva=rva,window_bytes=size,sha256=hashlib.sha256(code).hexdigest(),boundary_verified=False)
    ins,identity=window(FIX)
    old,=[w for w in prior["windows"] if w["rva"]==FIX]
    if identity["sha256"]!=old["sha256"]:raise ValueError("FixInitSpec window drift")
    iv=audit_window([i for i in ins if IV_START<=i.address<IV_END],named)
    primitives=[]
    for rva,(tn,mn) in RNG.items():
        if not any(m["type_name"]==tn and m["name"]==mn for m in targets[rva]):
            raise ValueError("RNG identity drift")
        code,info=window(rva)
        primitives.append(info|dict(aliases=[signature(raw,m) for m in targets[rva]],**audit_window(code,named)))
    result=dict(initial_spec_offsets=offsets,initial_spec_runtime_verified=False,
        rng_bound_arguments=limits,iv_region=identity|dict(start=IV_START,end_exclusive=IV_END,**iv),
        rng_primitives=primitives,exclusive_bounds_verified=False,iv_deduplication_verified=False,
        rng_algorithm_verified=False,fixed_seed_replay_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
