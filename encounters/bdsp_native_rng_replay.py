"""Bounded native RNG replay. No game process, native binary export or guessed proof.

Unicorn runs only the identity-checked constructor, NextUInt and named RNG
windows. Synthetic objects and stack are isolated; unsupported external calls,
memory accesses and nonreturning paths are reported, never patched to succeed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

MASK=(1<<64)-1
CTOR=25003232
NEXT=25006096
BOUNDED=38405168
OBJ=0x100000000
STACK=0x100010000
STOP=0x100020000
PAGE=4096

def rotl(x,k):
    return ((x<<k)|(x>>(64-k)))&MASK

def candidate_step(a,b,rotations):
    r,s,t=rotations
    total=(a+b)&MASK
    x=a^b
    return total,(rotl(a,r)^x^(x<<s))&MASK,rotl(x,t)

def classify(rows):
    """Only successful native returns can discriminate recurrence/output."""
    complete=[r for r in rows if r["status"]=="returned"]
    if not complete or len(complete)!=len(rows):return []
    matches=[]
    for off in (16,24,32):
        for rotations in ((24,16,37),(55,14,36)):
            for output in ("low32","high32"):
                ok=True
                for row in complete:
                    a,b=row["input_state"]
                    total,x,y=candidate_step(a,b,rotations)
                    expected=total&0xffffffff if output=="low32" else total>>32
                    after=row["state_candidates"].get(str(off))
                    if row["state_offset"]!=off or after!=[x,y] or row["return_u32"]!=expected:
                        ok=False;break
                if ok:matches.append(dict(state_offset=off,rotations=rotations,output=output))
    return matches

def execute(windows,entry,object_bytes,registers,*,extra_registers=None,stop_before=None,trace_sites=(),extra_data=None,capture_registers=(),instruction_budget=2048,capture_object_reads=False,entry_stack_bytes=0):
    from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE,UC_PROT_ALL,UC_PROT_READ,UC_MEM_READ, UcError
    from unicorn.arm64_const import UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_X30,UC_ARM64_REG_SP,UC_ARM64_REG_PC
    from unicorn import arm64_const
    if not 1<=instruction_budget<=32768:raise ValueError("invalid native instruction budget")
    if not 0<=entry_stack_bytes<=PAGE or entry_stack_bytes%16:
        raise ValueError("invalid synthetic entry stack reservation")
    uc=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
    pages=set()
    ranges=[]
    for rva,code in windows.items():
        for page in range(rva//PAGE*PAGE,(rva+len(code)+PAGE-1)//PAGE*PAGE,PAGE):
            if page not in pages:uc.mem_map(page,PAGE,UC_PROT_ALL);pages.add(page)
        uc.mem_write(rva,code)
        ranges.append((rva,rva+len(code)))
    uc.mem_map(OBJ,PAGE,UC_PROT_ALL)
    uc.mem_map(STACK,4*PAGE,UC_PROT_ALL)
    uc.mem_map(STOP,PAGE,UC_PROT_ALL)
    uc.mem_write(OBJ,object_bytes)
    data_ranges=[]
    for address,data in (extra_data or {}).items():
        if not data:raise ValueError("empty data range")
        for page in range(address//PAGE*PAGE,(address+len(data)+PAGE-1)//PAGE*PAGE,PAGE):
            if page not in pages:
                uc.mem_map(page,PAGE,UC_PROT_READ);pages.add(page)
        uc.mem_write(address,data)
        data_ranges.append((address,address+len(data)))
    uc.reg_write(UC_ARM64_REG_SP,STACK+4*PAGE-16-entry_stack_bytes)
    uc.reg_write(UC_ARM64_REG_X30,STOP)
    for r,v in zip((UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2),registers):
        uc.reg_write(r,v&MASK)
    for key,value in (extra_registers or {}).items():
        if key not in ({"x8","x9"} | {"x"+str(i) for i in range(19,29)}):
            raise ValueError("unsupported explicit live-in register")
        uc.reg_write(getattr(arm64_const,"UC_ARM64_REG_"+key.upper()),value&MASK)
    reason=[]
    trace=[]
    selected_trace=[]
    trace_sites=set(trace_sites)
    stop_sites=set(stop_before) if isinstance(stop_before,(tuple,list,set)) else ({stop_before} if stop_before is not None else set())
    def hook(machine,address,size,user):
        if address in stop_sites:
            reason.append("reached_boundary");machine.emu_stop();return
        if address==STOP:
            reason.append("returned");machine.emu_stop();return
        if not any(a<=address and address+size<=b for a,b in ranges):
            reason.append("outside_allowed_window");machine.emu_stop();return
        if len(trace)>=instruction_budget:
            reason.append("instruction_limit");machine.emu_stop();return
        trace.append(address)
        if address in trace_sites:
            selected_trace.append(dict(site=address,x0=machine.reg_read(UC_ARM64_REG_X0),x1=machine.reg_read(UC_ARM64_REG_X1)))
    uc.hook_add(UC_HOOK_CODE,hook)
    object_reads=[]
    def data_hook(machine,access,address,size,value,user):
        if capture_object_reads and access==UC_MEM_READ and OBJ<=address and address+size<=OBJ+len(object_bytes):
            object_reads.append(dict(site=machine.reg_read(UC_ARM64_REG_PC),offset=address-OBJ,width=size))
        # Do not let uninitialized NSO padding or unrelated mapped bytes supply data.
        if not (OBJ<=address and address+size<=OBJ+len(object_bytes) or STACK<=address and address+size<=STACK+4*PAGE or access==UC_MEM_READ and any(a<=address and address+size<=b for a,b in data_ranges)):
            reason.append("outside_synthetic_data");machine.emu_stop()
    uc.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,data_hook)
    try:
        uc.emu_start(entry,STOP+4,count=instruction_budget+2)
    except UcError as e:
        reason.append("emulator_error:"+str(e))
    status=reason[0] if reason else ("returned" if uc.reg_read(UC_ARM64_REG_PC)==STOP else "instruction_limit")
    captured={}
    for key in capture_registers:
        if key not in {"x"+str(i) for i in range(31)}:raise ValueError("unsupported capture register")
        captured[key]=uc.reg_read(getattr(arm64_const,"UC_ARM64_REG_"+key.upper()))
    after=bytes(uc.mem_read(OBJ,len(object_bytes)))
    return dict(status=status,return_u32=uc.reg_read(UC_ARM64_REG_X0)&0xffffffff,
        return_u64=uc.reg_read(UC_ARM64_REG_X0),executed=len(trace),last_rva=trace[-1] if trace else None,
        changed_bytes=[i for i,(a,b) in enumerate(zip(object_bytes,after)) if a!=b],selected_trace=selected_trace,captured_registers=captured,object_reads=object_reads,boundary_rva=uc.reg_read(UC_ARM64_REG_PC) if status=="reached_boundary" else None),after

def checked_windows(nso,report):
    rows=report["rng_primitives"]+report["rng_downstream"]
    selected={}
    for row in rows:
        rva=row["rva"]
        if rva not in (CTOR,NEXT,BOUNDED):continue
        code=nso.read(rva,row["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=row["sha256"]:
            raise ValueError("native replay window identity")
        selected[rva]=code
    if set(selected)!={CTOR,NEXT,BOUNDED}:raise ValueError("required replay windows unavailable")
    return selected

def expected_word(a,b,model):
    total,x,y=candidate_step(a,b,model["rotations"])
    return (total&0xffffffff if model["output"]=="low32" else total>>32),x,y

def chain_replay(windows,model,vectors,steps=64):
    """Compare sequential state evolution, not merely isolated next calls."""
    offset=model["state_offset"]
    results=[]
    for a,b in vectors:
        obj=bytearray(128)
        struct.pack_into("<QQ",obj,offset,a,b)
        failures=[];matched=0
        for i in range(steps):
            expected,x,y=expected_word(a,b,model)
            r,after=execute(windows,NEXT,bytes(obj),(OBJ,0,0))
            actual=struct.unpack_from("<QQ",after,offset)
            if r["status"]!="returned" or r["return_u32"]!=expected or actual!=(x,y):
                failures.append(dict(step=i,status=r["status"],expected_u32=expected,
                    actual_u32=r["return_u32"],expected_state=[hex(x),hex(y)],
                    actual_state=[hex(n) for n in actual]))
                break
            matched+=1
            obj=bytearray(after);a,b=x,y
        results.append(dict(matched_steps=matched,expected_steps=steps,
            final_state=[hex(a),hex(b)],failures=failures))
    return results

def classify_bound_samples(rows):
    """Discriminate modulo vs multiply-high only for complete sample groups."""
    out=[]
    for ptr_off in (16,24,32):
        group=[r for r in rows if r["pointer_offset"]==ptr_off]
        if not group or any(r["status"]!="returned" or not r["state_transition_match"] for r in group):
            continue
        for rule in ("modulo","multiply_high"):
            if all(r["return_u32"]==(r["raw_u32"]%r["bound"] if rule=="modulo" else
                (r["raw_u32"]*r["bound"])>>32) for r in group):
                out.append(dict(pointer_offset=ptr_off,rule=rule,samples=len(group)))
    return out

def bounded_differential(windows,model):
    rows=[]
    off=model["state_offset"]
    states=((1,2),(0x0123456789abcdef,0xfedcba9876543210),
        (0x1234567812345678,0x56789abc98765432),(0x1020304050607080,0x9080706050403020))
    for ptr_off in (16,24,32):
        for a,b in states:
            raw,x,y=expected_word(a,b,model)
            for bound in (1,6,25,32,0x80000001,0xffffffff):
                obj=bytearray(160)
                struct.pack_into("<Q",obj,ptr_off,OBJ+64)
                struct.pack_into("<QQ",obj,64+off,a,b)
                r,after=execute(windows,BOUNDED,bytes(obj),(OBJ,bound,0))
                actual=struct.unpack_from("<QQ",after,64+off)
                rows.append(dict(pointer_offset=ptr_off,input_state=[hex(a),hex(b)],bound=bound,
                    raw_u32=raw,return_u32=r["return_u32"],status=r["status"],
                    state_transition_match=actual==(x,y)))
    return dict(samples=rows,matches=classify_bound_samples(rows))

def operand_evidence(windows):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    return {str(rva):[dict(rva=i.address,operation=i.mnemonic,operands=i.op_str)
        for i in md.disasm(code,rva)] for rva,code in windows.items()}

def replay(windows):
    rows=[]
    vectors=[(1,2),(0xffffffffffffffff,1),(0x0123456789abcdef,0xfedcba9876543210),(0x82a2b175229d6a5b,0x123456789abcdef)]
    for off in (16,24,32):
        for a,b in vectors:
            obj=bytearray(128)
            struct.pack_into("<QQ",obj,off,a,b)
            r,after=execute(windows,NEXT,bytes(obj),(OBJ,0,0))
            r.update(state_offset=off,input_state=[a,b],state_candidates={str(k):list(struct.unpack_from("<QQ",after,k)) for k in (16,24,32)})
            rows.append(r)
    groups={str(off):classify([r for r in rows if r["state_offset"]==off]) for off in (16,24,32)}
    ctor=[]
    for seed in (0,1,0x12345678,0xffffffffffffffff):
        r,after=execute(windows,CTOR,bytes(128),(OBJ,seed,0))
        ctor.append(r|dict(seed=seed,state_candidates={str(k):list(struct.unpack_from("<QQ",after,k)) for k in (16,24,32)}))
    bounded=[]
    # RandomGenerator is a wrapper; candidate reference offsets are tested, not assumed.
    for ptr_off in (16,24,32):
        for bound in (6,25,32,0xffffffff):
            obj=bytearray(128);inner=OBJ+64
            struct.pack_into("<Q",obj,ptr_off,inner)
            struct.pack_into("<QQ",obj,64+16,0x0123456789abcdef,0xfedcba9876543210)
            r,after=execute(windows,BOUNDED,bytes(obj),(OBJ,bound,0))
            bounded.append(r|dict(pointer_offset=ptr_off,bound=bound,
                inner_state_after=list(struct.unpack_from("<QQ",after,80))))
    models=[m for group in groups.values() for m in group]
    chains=[];differential=None
    if len(models)==1:
        chains=chain_replay(windows,models[0],vectors)
        differential=bounded_differential(windows,models[0])
    return dict(next_uint_samples=rows,transition_candidate_matches=groups,constructor_samples=ctor,
        sequential_replay=chains,bounded_differential=differential,
        bounded_samples=bounded,full_generator_verified=False,seed_expansion_verified=False,
        bound_mapping_verified=False,transition_universal_proof=False)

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
    result=replay(windows)
    result["window_hashes"]={str(k):hashlib.sha256(v).hexdigest() for k,v in windows.items()}
    result["operand_evidence"]=operand_evidence(windows)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    # Preserve exact 64-bit integers in the JSON file; emit native operands and summary in CI.
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
