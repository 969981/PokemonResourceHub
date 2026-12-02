"""Seeded IV subregion differential against original ARM64 instructions.

Only the synthetic InitialSpec, array and RNG objects are initialized; no
external runtime calls are stubbed. Candidate live-ins are inferred from
pinned operand sites and exposed in the report, not searched for a match.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,BOUNDED,NEXT,execute,checked_windows
from bdsp_native_seeded_rng import NativeSeededRng

FIX=33896384
START=33897244
END=33897932
ALTERNATE_END=33898252
SPEC=0
ARRAY=128
WRAPPER=256
INNER=320

def reference(seed,count,initial_iv=None):
    return generate_iv(NativeSeededRng(seed),count,initial_iv)

def generate_iv(rng,count,initial_iv=None):
    # Candidate semantics: reset slots when count is positive, draw positions
    # until count distinct slots are marked, then fill remaining sentinels.
    if not 0<=count<=5:raise ValueError("supported count 0..5; native 6 branch unresolved")
    initial_iv=[-1]*6 if initial_iv is None else list(initial_iv)
    if len(initial_iv)!=6 or any(v not in range(-1,32) for v in initial_iv):
        raise ValueError("invalid IV input")
    iv=[-1]*6 if count else initial_iv.copy();draws=[];selected=[]
    while len(selected)<count:
        pos=rng.get_rand(6);draws.append(6)
        if iv[pos]==-1:
            iv[pos]=31;selected.append(pos)
    for i,v in enumerate(iv):
        if v==-1:
            iv[i]=rng.get_rand(32);draws.append(32)
    return dict(iv=iv,draw_bounds=draws,selected=selected,duplicate_draws=draws.count(6)-count,
        state=[rng.s0,rng.s1])

def live_ins(code):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    from capstone.arm64 import ARM64_OP_REG,ARM64_OP_MEM,ARM64_OP_IMM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    ins={i.address:i for i in md.disasm(code,FIX)}
    i=ins[START]
    if i.mnemonic!="ldrb" or i.operands[1].type!=ARM64_OP_MEM or i.operands[1].mem.disp!=84:
        raise ValueError("talentVNum live-in anchor drift")
    spec=i.reg_name(i.operands[1].mem.base)
    calls=[i for i in ins.values() if START<=i.address<END and i.mnemonic=="bl" and i.operands[0].imm==BOUNDED]
    if len(calls)!=7:raise ValueError("seeded call count drift")
    regs=[]
    for call in calls:
        for pc in range(call.address-4,max(START-4,call.address-32),-4):
            x=ins[pc]
            if x.mnemonic=="mov" and len(x.operands)==2 and all(o.type==ARM64_OP_REG for o in x.operands) and x.reg_name(x.operands[0].reg)=="x0":
                regs.append(x.reg_name(x.operands[1].reg));break
        else:raise ValueError("missing RNG receiver origin")
    if len(set(regs))!=1:raise ValueError("ambiguous RNG receiver registers")
    wrapper=regs[0]
    allowed={"x"+str(n) for n in range(19,29)}
    if spec not in allowed or wrapper not in allowed or spec==wrapper:
        raise ValueError("unsupported live-in identities")
    live={spec:OBJ+SPEC,wrapper:OBJ+WRAPPER}
    # An explicit zero/nonzero branch into the nonseeded selection area
    # provides a separate flag only if not already bound to an object.
    flags=[]
    for i in ins.values():
        if not 33897408<=i.address<33897436 or i.mnemonic not in ("cbz","cbnz"):
            continue
        target=i.operands[-1].imm
        if not 33897500<=target<33897576:continue
        name=i.reg_name(i.operands[0].reg)
        reg="x"+name[1:] if name.startswith("w") else name
        value=1 if i.mnemonic=="cbz" else 0
        if reg in live:
            if bool(live[reg])!=bool(value):raise ValueError("seed branch disagrees with object live-in")
        elif reg in allowed:live[reg]=value
        else:raise ValueError("unsupported seed selector live-in")
        flags.append(dict(site=i.address,register=reg,value=value,target=target))
    # A prefilled sixth slot branches around the first ability check to the
    # duplicate check at the unseeded join. Both are IV-region exit points.
    last_test=ins[33897896]
    if last_test.mnemonic!="b.ne" or last_test.operands[-1].imm!=ALTERNATE_END:
        raise ValueError("alternate IV exit drift")
    if spec!="x19" or wrapper!="x20":raise ValueError("verified live-in drift")
    return live,dict(spec=spec,wrapper=wrapper,flags=flags,exit_sites=[END,ALTERNATE_END],
        operands=[dict(site=i.address,operation=i.mnemonic,operands=i.op_str) for i in ins.values() if START<=i.address<END])

def replay(windows,live):
    rows=[]
    seeds=[0,1,2,3,4,5,0x12345678,0xffffffffffffffff]+[i*0x123456789 for i in range(1,9)]
    for seed in seeds:
        for count in range(6):
          for initial_iv in ([-1]*6,[31,5,-1,17,-1,31]):
            expected=reference(seed,count,initial_iv)
            initial=NativeSeededRng(seed)
            obj=bytearray(512)
            struct.pack_into("<Q",obj,SPEC+72,OBJ+ARRAY)
            struct.pack_into("<B",obj,SPEC+84,count)
            struct.pack_into("<I",obj,ARRAY+24,6)
            struct.pack_into("<6h",obj,ARRAY+32,*initial_iv)
            struct.pack_into("<Q",obj,WRAPPER+16,OBJ+INNER)
            struct.pack_into("<QQ",obj,INNER+32,initial.s0,initial.s1)
            r,after=execute(windows,START,bytes(obj),(0,0,0),extra_registers=live,
                stop_before=(END,ALTERNATE_END),trace_sites=(BOUNDED,33897476))
            iv=list(struct.unpack_from("<6h",after,ARRAY+32))
            state=list(struct.unpack_from("<QQ",after,INNER+32))
            bounds=[x["x1"]&0xffffffff for x in r["selected_trace"] if x["site"]==BOUNDED]
            successful=sum(x["site"]==33897476 for x in r["selected_trace"])
            ok=r["status"]=="reached_boundary" and iv==expected["iv"] and state==expected["state"] and bounds==expected["draw_bounds"] and successful==count
            rows.append(dict(seed=hex(seed),count=count,initial_iv=initial_iv,status=r["status"],matched=ok,
                boundary_rva=r["boundary_rva"],successful_selections=successful,
                expected_iv=expected["iv"],actual_iv=iv,expected_draws=expected["draw_bounds"],actual_draws=bounds,
                expected_state=list(map(hex,expected["state"])),actual_state=list(map(hex,state)),
                duplicate_draws=expected["duplicate_draws"],last_rva=r["last_rva"]))
    return rows

def main():
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rng",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path);g.add_argument("--public-pinned",action="store_true")
    a=p.parse_args()
    nso=NSO(load(a.source.resolve() if a.source else None))
    report=json.loads(a.rng.read_text(encoding="utf-8"))
    windows=checked_windows(nso,report)
    iv=report["iv_region"]
    code=nso.read(FIX,iv["window_bytes"])
    if hashlib.sha256(code).hexdigest()!=iv["sha256"]:raise ValueError("FixInitSpec identity drift")
    windows[FIX]=code
    rows=[];evidence={};error=None
    try:
        live,evidence=live_ins(code)
        rows=replay(windows,live)
    except ValueError as exc:
        error=str(exc)
    result=dict(samples=rows,matched=sum(r["matched"] for r in rows),expected=192,
        matched_duplicate_cases=sum(r["matched"] and r["duplicate_draws"]>0 for r in rows),
        live_in_evidence=evidence,error=error,full_generator_verified=False,
        count_six_verified=False,unseeded_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps(result,sort_keys=True),flush=True)
    if result["matched"]!=192 or not result["matched_duplicate_cases"]:
        raise ValueError("native IV subregion differential not accepted")
if __name__=="__main__":main()
