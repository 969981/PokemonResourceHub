"""Recover bounded IV selection and RNG primitive evidence from pinned BDSP NSO.

The audit records instruction-derived facts, not a guessed executable RNG.
Back edges are structural candidates, not a proof of loop feasibility.
"""
import argparse
from bisect import bisect_right
from collections import defaultdict,deque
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
    return dict(branches=branches,calls=calls,memory=memory,immediates=immediates,
        operand_evidence=[dict(site=i.address,operation=i.mnemonic,operands=i.op_str) for i in ins])

def array_trace(ins,start):
    """Track register provenance for InitialSpec.talentPower and RNG sites.
    Origins identify static producers, not concrete values across loop iterations.
    Unknown aliases, stack spills and transformed values are not inferred.
    """
    bypc={i.address:i for i in ins}
    states={start:{"x0":("object","pFixSpec"),"x1":("object","spec")}}
    q=deque([start]);steps=0
    def reg(n):
        if n=="fp":return "x29"
        return "x"+n[1:] if len(n)>1 and n[0] in "wx" and n[1:].isdigit() else n
    def value(i,o,s):
        if o.type==ARM64_OP_IMM:return ("imm",o.imm<<o.shift.value)
        if o.type==ARM64_OP_REG:
            n=i.reg_name(o.reg)
            if n in ("wzr","xzr"):return ("imm",0)
            if o.shift.value or o.ext:return None
            return s.get(reg(n))
    def mem(i,o,s):
        if o.type!=ARM64_OP_MEM or i.writeback:return None
        return s.get(reg(i.reg_name(o.mem.base)))
    def transfer(i,old):
        m,ops=i.mnemonic,i.operands
        if m in ("bl","blr"):
            s={k:v for k,v in old.items() if k in {"x"+str(n) for n in range(19,30)}}
            if m=="bl" and ops and ops[0].type==ARM64_OP_IMM and ops[0].imm in RNG and RNG[ops[0].imm][1] in ("GetRand","GetValue"):
                s["x0"]=("rng_result_site",i.address,ops[0].imm)
            return s
        s=old.copy()
        try:
            _,writes=i.regs_access()
            for r in writes:s.pop(reg(i.reg_name(r)),None)
        except Exception:return {}
        if len(ops)<2 or ops[0].type!=ARM64_OP_REG:return s
        dst=i.reg_name(ops[0].reg);v=None
        if m in ("mov","movz"):
            v=value(i,ops[1],old)
        elif m in ("ldr","ldur","ldrb","ldurb","ldrh","ldurh","ldrsh","ldursh","ldrsw"):
            base=mem(i,ops[1],old)
            if base and not ops[1].mem.index:
                if base[0]=="object" and ops[1].mem.disp==72 and dst.startswith("x") and m in ("ldr","ldur"):
                    v=("array",base[1],0)
                elif base[0]=="object":
                    v=("field_read_site",base[1],ops[1].mem.disp,i.address)
            if base and base[0] in ("array","array_index_address_site"):
                v=("array_read_site",i.address)
        elif m=="add" and len(ops)==3 and dst.startswith("x"):
            base=value(i,ops[1],old);off=value(i,ops[2],old)
            if base and base[0]=="array" and off and off[0]=="imm":
                v=("array",base[1],base[2]+off[1])
                # Keep the lattice finite even if a loop increments a pointer.
                if abs(v[2])>4096:v=None
            elif base and base[0]=="array" and ops[2].type==ARM64_OP_REG:
                v=("array_index_address_site",base[1],base[2],i.address)
        if v and v[0] in ("array","array_index_address_site","object") and not dst.startswith("x"):
            v=None
        if v is not None and dst not in ("wzr","xzr","sp","wsp"):s[reg(dst)]=v
        return s
    def succ(i):
        m=i.mnemonic
        if m in ("ret","br","eret","brk"):return []
        if m=="b" or m.startswith("b.") or m in ("cbz","cbnz","tbz","tbnz"):
            if not i.operands or i.operands[-1].type!=ARM64_OP_IMM:return []
            t=i.operands[-1].imm
            return [t] if m=="b" else [t,i.address+4]
        return [i.address+4]
    while q:
        pc=q.popleft();steps+=1
        if steps>50000:raise ValueError("array provenance convergence limit")
        state=transfer(bypc[pc],states[pc])
        for dst in succ(bypc[pc]):
            if dst not in bypc:continue
            new={k:v for k,v in states[dst].items() if state.get(k)==v} if dst in states else state
            if dst not in states or new!=states[dst]:states[dst]=new;q.append(dst)
    accesses=[];comparisons=[];index_addresses=[]
    for pc,s in sorted(states.items()):
        if not IV_START<=pc<IV_END:continue
        i=bypc[pc];ops=i.operands;m=i.mnemonic
        if m=="add" and len(ops)==3 and ops[0].type==ARM64_OP_REG:
            base=value(i,ops[1],s)
            if base and base[0]=="array" and ops[2].type==ARM64_OP_REG:
                index_addresses.append(dict(site=pc,base=base,index_register=i.reg_name(ops[2].reg),
                    index_origin=s.get(reg(i.reg_name(ops[2].reg))),operands=i.op_str))
        if len(ops)>=2 and ops[-1].type==ARM64_OP_MEM and m.startswith(("ldr","ldur","str","stur","ldp","stp")):
            base=mem(i,ops[-1],s)
            if base and base[0] in ("array","array_index_address_site"):
                index=ops[-1].mem.index
                accesses.append(dict(site=pc,operation=m,base_origin=base,offset=ops[-1].mem.disp,
                    index_register=i.reg_name(index) if index else None,
                    index_origin=s.get(reg(i.reg_name(index))) if index else None,
                    source_origins=[value(i,o,s) for o in ops[:-1]] if m.startswith("st") else [],
                    operands=i.op_str))
        if m in ("cmp","cmn","tst","cbz","cbnz","tbz","tbnz"):
            origins=[value(i,o,s) for o in ops]
            if any(v and v[0] in ("array_read_site","rng_result_site","field_read_site") for v in origins):
                comparisons.append(dict(site=pc,operation=m,origins=origins,operands=i.op_str,
                    following_branch=bypc[pc+4].mnemonic if pc+4 in bypc and bypc[pc+4].mnemonic.startswith("b.") else None))
    return dict(accesses=accesses,index_addresses=index_addresses,comparisons=comparisons,
        reachable_instructions=len(states),array_deduplication_verified=False)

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

def verify_rng_call_sites(rows):
    expected={33897436:(38405168,6),33897512:(38404624,6),
        33897616:(38405168,32),33897672:(38405168,32),33897732:(38405168,32),
        33897792:(38405168,32),33897852:(38405168,32),33897912:(38405168,32),
        33898656:(38405168,25),33898672:(38404624,25)}
    seen={r["site"]:(r["target"],r["bound_argument"]) for r in rows}
    if any(seen.get(k)!=v for k,v in expected.items()):
        raise ValueError("native RNG callsite contract drift")
    return [dict(site=k,target=v[0],bound_argument=v[1]) for k,v in sorted(expected.items())]

def loop_candidates(iv,trace,limits):
    result=[]
    for b in iv["branches"]:
        if not b["back_edge"]:continue
        start,end=b["target"],b["site"]
        within=lambda row:start<=row["site"]<=end
        result.append(dict(header=start,latch=end,branch=b["operation"],
            rng_calls=[r for r in limits if within(r)],
            array_accesses=[r for r in trace["accesses"] if within(r)],
            comparisons=[r for r in trace["comparisons"] if within(r)],
            loop_semantics_verified=False))
    return result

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
    offsets=verify_fields(prior);limits=observed_rng_limits(prior);call_contract=verify_rng_call_sites(limits)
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
    array_evidence=array_trace(ins,FIX)
    primitives=[]
    for rva,(tn,mn) in RNG.items():
        if not any(m["type_name"]==tn and m["name"]==mn for m in targets[rva]):
            raise ValueError("RNG identity drift")
        code,info=window(rva)
        primitives.append(info|dict(aliases=[signature(raw,m) for m in targets[rva]],**audit_window(code,named)))
    # Expand only named direct or unconditional tail transfers to executable method entries.
    seen=set(RNG);pending=deque((x,1) for p in primitives for x in [c["target"] for c in p["calls"]]+[b["target"] for b in p["branches"] if b["operation"]=="b" and not b["internal"]] if x in targets and x not in seen)
    downstream=[];unresolved_windows=[]
    while pending and len(downstream)<32:
        rva,depth=pending.popleft()
        if rva in seen:continue
        seen.add(rva)
        try:
            code,info=window(rva)
        except ValueError as exc:
            unresolved_windows.append(dict(rva=rva,error=str(exc)))
            continue
        audit=audit_window(code,named)
        downstream.append(info|dict(depth=depth,aliases=[signature(raw,m) for m in targets[rva]],**audit))
        if depth<2:
            for t in [c["target"] for c in audit["calls"]]+[b["target"] for b in audit["branches"] if b["operation"]=="b" and not b["internal"]]:
                if t in targets and t not in seen:pending.append((t,depth+1))
    result=dict(initial_spec_offsets=offsets,initial_spec_runtime_verified=False,
        rng_bound_arguments=limits,rng_callsite_contract=call_contract,iv_loop_candidates=loop_candidates(iv,array_evidence,limits),iv_region=identity|dict(start=IV_START,end_exclusive=IV_END,**iv),
        fix_init_spec_operand_evidence=[dict(site=i.address,operation=i.mnemonic,operands=i.op_str) for i in ins],
        rng_primitives=primitives,rng_downstream=downstream,unresolved_windows=unresolved_windows,frontier_pending=len(pending),iv_array_provenance=array_evidence,exclusive_bounds_verified=False,iv_deduplication_verified=False,
        rng_algorithm_verified=False,fixed_seed_replay_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    # Full operands stay in the derived artifact; concise log keeps all loop and array facts.
    def compact(p):
        return {k:v for k,v in p.items() if k not in ("operand_evidence","memory")} | {"memory_access_count":len(p["memory"])}
    print(json.dumps({k:v for k,v in result.items() if k!="fix_init_spec_operand_evidence"}|dict(iv_region=compact(result["iv_region"]),rng_primitives=[compact(p) for p in primitives],rng_downstream=[compact(p) for p in downstream]),sort_keys=True),flush=True)
if __name__=="__main__":main()
