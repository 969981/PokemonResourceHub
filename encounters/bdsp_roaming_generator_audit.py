"""Bounded native CreateSimpleParty argument-origin and named callee audit.

Origins are conservative candidates, not a runtime trace. Incoming stack reads
assume no aliasing write by a callee; no semantic or full-function claim.
"""
import argparse
from bisect import bisect_right
from collections import defaultdict,deque
import hashlib
import json
from pathlib import Path
import re
from bdsp_nso_codegen import NSO,load
from bdsp_static_inventory import fetch
from bdsp_metadata_images import bind
from bdsp_native_call_windows import all_method_names
from bdsp_roaming_signature_audit import signature
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_REG,ARM64_OP_IMM,ARM64_OP_MEM

CREATE=46377280
PARAMS=("monsNo0","level0","monsNo1","level1","party","sex","seikaku","sex1","seikaku1","form0","form1","talentVNum")
SLOTS={0:"seikaku1",8:"form0",16:"form1",24:"talentVNum"}
def reg(n):
    if n in ("fp","w29"):
        return "x29"
    return "x"+n[1:] if re.fullmatch(r"[wx][0-9]+",n) else n

def join(a,b):
    return {k:v for k,v in a.items() if b.get(k)==v}

def origin_trace(ins,start):
    bypc={i.address:i for i in ins}
    initial={"sp":("sp",0)}|{"x"+str(i):("arg",n) for i,n in enumerate(PARAMS[:8])}
    states={start:initial}
    q=deque([start])
    iterations=0
    def value(i,o,s):
        if o.type==ARM64_OP_REG:
            n=i.reg_name(o.reg)
            if n in ("wzr","xzr"):
                return ("imm",0)
            return s.get(reg(n))
        if o.type==ARM64_OP_IMM:
            return ("imm",o.imm<<o.shift.value)
        return None
    def transfer(i,old):
        m,ops=i.mnemonic,i.operands
        if m in ("bl","blr"):
            s={k:v for k,v in old.items() if k=="sp" or re.fullmatch(r"x(19|2[0-9])",k)}
            if m=="bl" and ops and ops[0].type==ARM64_OP_IMM and ops[0].imm==2817104:
                # Candidate allocator: returned value tagged by callsite, not a proven type.
                s["x0"]=("allocation_candidate",i.address)
            return s
        s=old.copy()
        try:
            _,writes=i.regs_access()
            for r in writes:
                s.pop(reg(i.reg_name(r)),None)
        except Exception:
            return {}
        # Track frame adjustment for pre/post-index memory operands.
        if i.writeback:
            mem=next((o.mem for o in ops if o.type==ARM64_OP_MEM),None)
            if mem is not None and not mem.index:
                k=reg(i.reg_name(mem.base))
                v=old.get(k)
                delta=mem.disp or (ops[-1].imm if ops[-1].type==ARM64_OP_IMM else 0)
                if v and v[0]=="sp":
                    s[k]=("sp",v[1]+delta)
        if len(ops)<2 or ops[0].type!=ARM64_OP_REG:
            return s
        dest=reg(i.reg_name(ops[0].reg))
        v=None
        if m=="mov":
            v=value(i,ops[1],old)
        elif m in ("uxtb","uxth","sxtb","sxth"):
            src=value(i,ops[1],old)
            if src and src[0]=="arg":
                v=src
        elif m in ("add","sub") and len(ops)==3 and ops[2].type==ARM64_OP_IMM:
            base=value(i,ops[1],old)
            if base and base[0]=="sp":
                v=("sp",base[1]+(1 if m=="add" else -1)*(ops[2].imm<<ops[2].shift.value))
        elif m in ("ldr","ldur","ldrb","ldurb","ldrh","ldurh","ldrsw","ldursh","ldrsh") and ops[1].type==ARM64_OP_MEM:
            mem=ops[1].mem
            base=old.get(reg(i.reg_name(mem.base)))
            if base and base[0]=="sp" and not mem.index and not i.writeback:
                offset=base[1]+mem.disp
                if offset in SLOTS:
                    v=("arg",SLOTS[offset])
        if v is not None and dest!="xzr":
            s[dest]=v
        return s
    def successors(i):
        m=i.mnemonic
        if m in ("ret","br","eret","brk"):
            return []
        if m=="b" or m.startswith("b.") or m in ("cbz","cbnz","tbz","tbnz"):
            if not i.operands or i.operands[-1].type!=ARM64_OP_IMM:
                return []
            t=i.operands[-1].imm
            return [t] if m=="b" else [t,i.address+4]
        return [i.address+4]
    while q:
        pc=q.popleft()
        iterations+=1
        if iterations>50000:
            raise ValueError("origin convergence limit")
        s=transfer(bypc[pc],states[pc])
        for dst in successors(bypc[pc]):
            if dst not in bypc:
                continue
            nxt=join(states[dst],s) if dst in states else s
            if dst not in states or states[dst]!=nxt:
                states[dst]=nxt
                q.append(dst)
    calls=[];comparisons=[];stack_loads=[];object_stores=[]
    for pc,s in sorted(states.items()):
        i=bypc[pc];ops=i.operands
        if i.mnemonic=="bl" and ops and ops[0].type==ARM64_OP_IMM:
            calls.append(dict(site=pc,target=ops[0].imm,argument_origins={k:v[1] for k,v in s.items() if re.fullmatch(r"x[0-7]",k) and v[0]=="arg"},allocation_argument_candidates={k:v[1] for k,v in s.items() if re.fullmatch(r"x[0-7]",k) and v[0]=="allocation_candidate"}))
        if i.mnemonic in ("cmp","cmn","tst","subs","ands","cbz","cbnz","tbz","tbnz"):
            vals=[value(i,o,s) for o in ops]
            if any(v and v[0]=="arg" for v in vals):
                following=bypc.get(pc+4)
                comparisons.append(dict(site=pc,operation=i.mnemonic,operand_origins=vals,
                    following_branch=following.mnemonic if following and following.mnemonic.startswith("b.") else None))
        if i.mnemonic.startswith(("ldr","ldur")) and len(ops)>1 and ops[1].type==ARM64_OP_MEM:
            mem=ops[1].mem;base=s.get(reg(i.reg_name(mem.base)))
            if base and base[0]=="sp" and not mem.index and not i.writeback and base[1]+mem.disp in SLOTS:
                off=base[1]+mem.disp
                stack_loads.append(dict(site=pc,parameter=SLOTS[off],entry_sp_offset=off,operation=i.mnemonic))
        if i.mnemonic in ("str","stur","strb","sturb","strh","sturh","stp","stnp") and len(ops)>=2 and ops[-1].type==ARM64_OP_MEM and not i.writeback:
            mem=ops[-1].mem
            base=s.get(reg(i.reg_name(mem.base)))
            if base and base[0]=="allocation_candidate" and not mem.index:
                offset=mem.disp
                for op in ops[:-1]:
                    if op.type!=ARM64_OP_REG:
                        break
                    name=i.reg_name(op.reg)
                    if not re.fullmatch(r"[wx][0-9]+|[wx]zr",name):
                        break
                    width=1 if i.mnemonic in ("strb","sturb") else 2 if i.mnemonic in ("strh","sturh") else 4 if name.startswith("w") else 8
                    object_stores.append(dict(site=pc,allocation_site=base[1],offset=offset,width=width,origin=value(i,op,s)))
                    offset+=width
    return dict(calls=calls,comparisons=comparisons,entry_stack_load_candidates=stack_loads,object_store_candidates=object_stores,reachable_instructions=len(states),iterations=iterations)

def inspect(nso,raw,mapping):
    module,=mapping["candidates"]
    names=all_method_names(raw,bind(raw))
    if set(names)!=set(range(1,module["method_count"]+1)):
        raise ValueError("method RID coverage")
    targets=defaultdict(list)
    for rid,m in names.items():
        ptr=nso.ptr(module["method_table_rva"]+8*(rid-1))
        if ptr:
            if not nso.in_text(ptr):
                raise ValueError("nontext method pointer")
            targets[ptr].append(m)
    root=[m for m in targets[CREATE] if m["name"]=="CreateSimpleParty" and m["type_name"]=="EncountTools"]
    m,=root
    sig=signature(raw,m)
    if not sig["is_static"] or tuple(p["name"] for p in sig["parameters"])!=PARAMS:
        raise ValueError("CreateSimpleParty signature drift")
    starts=sorted(targets)
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    def window(rva):
        i=bisect_right(starts,rva)
        end=starts[i] if i<len(starts) else nso.segments[0]["rva"]+nso.segments[0]["size"]
        length=min(end-rva,4096)
        code=nso.read(rva,length)
        ins=list(md.disasm(code,rva))
        if not ins or len(ins)*4!=length:
            raise ValueError("incomplete window decode")
        return ins,dict(rva=rva,window_bytes=length,sha256=hashlib.sha256(code).hexdigest(),boundary_verified=False)
    ins,identity=window(CREATE)
    trace=origin_trace(ins,CREATE)
    for call in trace["calls"]:
        call["aliases"]=[signature(raw,m) for m in targets.get(call["target"],[])]
    # Expand named direct callees relevant to Pokemon generation; retain ambiguity.
    children=[]
    for rva in sorted({c["target"] for c in trace["calls"]}):
        aliases=targets.get(rva,[])
        if not any(re.search(r"InitialSpec|Pokemon|PokePara|CoreParam|Talent|Seikaku|Sex|Random|Create|Form",m["type_name"]+"."+m["name"],re.I) for m in aliases):
            continue
        child,info=window(rva)
        calls=[]
        for i in child:
            if i.mnemonic=="bl" and i.operands and i.operands[0].type==ARM64_OP_IMM:
                target=i.operands[0].imm
                calls.append(dict(site=i.address,target=target,aliases=targets.get(target,[])))
        children.append(info|dict(aliases=[signature(raw,m) for m in aliases],direct_calls=calls))
    return dict(root=identity|dict(signature=sig,**trace),children=children,
        sentinel_semantics_verified=False,iv_generation_verified=False,
        function_boundaries_verified=False,runtime_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mapping",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--public-pinned",action="store_true");g.add_argument("--source",type=Path)
    a=p.parse_args()
    root=a.source.resolve() if a.source else None
    raw,_=fetch("metadata",root)
    nso=NSO(load(root));nso.dynamic()
    result=inspect(nso,raw,json.loads(a.mapping.read_text(encoding="utf-8")))
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":
    main()
