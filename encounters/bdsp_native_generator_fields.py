"""Audit InitialSpec field-offset table candidates and Factory field/RNG provenance.

Only exact observed anchors are used to rank structural candidates. A candidate
metadata registration is not claimed to be the live runtime registration.
"""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path
import re
import struct
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_REG,ARM64_OP_IMM,ARM64_OP_MEM
from bdsp_nso_codegen import NSO,load
from bdsp_static_inventory import fetch
from bdsp_metadata_images import bind
from bdsp_native_call_windows import all_method_names

ANCHORS={"monsno":56,"formno":60,"level":62,"sex":64,"seikaku":66,"talentVNum":84}
FIX=33896384
INIT=33898816

def offset_candidates(nso,nt,typ):
    count=struct.pack("<Q",nt)
    rows=[]
    fields=typ["fields"]
    for seg in nso.segments[1:]:
        data=seg["data"]
        at=0
        while True:
            at=data.find(count,at)
            if at<0:
                break
            address=seg["rva"]+at
            at+=1
            if address%8:
                continue
            try:
                # Il2CppMetadataRegistration: fieldOffsetsCount/pointer,
                # typeDefinitionsSizesCount/pointer are adjacent pairs.
                if nso.u64(address+16)!=nt:
                    continue
                table=nso.ptr(address+8)
                sizes=nso.ptr(address+24)
                if table%8 or sizes%8 or not table or not sizes:
                    continue
                nso.read(table,nt*8)
                nso.read(sizes,nt*8)
                fieldrow=nso.ptr(table+8*typ["type_index"])
                sizerow=nso.ptr(sizes+8*typ["type_index"])
                if not fieldrow or not sizerow:
                    continue
                offsets=struct.unpack("<"+"i"*len(fields),nso.read(fieldrow,len(fields)*4))
                values={f["name"]:offsets[i] for i,f in enumerate(fields)}
                if any(values.get(k)!=v for k,v in ANCHORS.items()):
                    continue
                size=struct.unpack("<I",nso.read(sizerow,4))[0]
                if not max(ANCHORS.values())<size<=4096:
                    continue
                # Check the preceding typesCount and methodSpecsCount pairs.
                # Their counts need not equal type definitions count.
                prefix=[]
                for delta in (-64,-48,-32,-16):
                    n=nso.u64(address+delta)
                    p=nso.ptr(address+delta+8)
                    prefix.append(dict(count=n,pointer=p))
                if any(x["count"]>10000000 for x in prefix):
                    continue
                rows.append(dict(field_count_rva=address,registration_candidate_rva=address-80,
                    field_offset_table=table,type_size_table=sizes,field_row=fieldrow,
                    instance_size_candidate=size,fields=[f|dict(offset_candidate=values[f["name"]]) for f in fields],
                    preceding_pairs=prefix,anchor_matches=len(ANCHORS),runtime_verified=False))
            except (ValueError,struct.error):
                continue
    return rows

def reg(n):
    if n=="fp": return "x29"
    return "x"+n[1:] if re.fullmatch(r"[wx][0-9]+",n) else n

def provenance(ins,start,initial,named):
    """Must-equal CFG join of register origins; no memory-value persistence."""
    bypc={i.address:i for i in ins}
    states={start:initial}
    q=deque([start])
    steps=0
    def val(i,o,s):
        if o.type==ARM64_OP_IMM:
            return ("imm",o.imm<<o.shift.value)
        if o.type==ARM64_OP_REG:
            n=i.reg_name(o.reg)
            if n in ("wzr","xzr"):
                return ("imm",0)
            if o.shift.value or o.ext:
                return None
            return s.get(reg(n))
    def mem(i,o,s):
        if o.type!=ARM64_OP_MEM or o.mem.index or i.writeback:
            return None
        base=s.get(reg(i.reg_name(o.mem.base)))
        if base and base[0]=="object":
            return base[1],o.mem.disp
    def transfer(i,old):
        m,ops=i.mnemonic,i.operands
        if m in ("bl","blr"):
            s={k:v for k,v in old.items() if re.fullmatch(r"x(19|2[0-9])",k)}
            if m=="bl" and ops and ops[0].type==ARM64_OP_IMM:
                target=ops[0].imm
                if target in named:
                    s["x0"]=("call_result_candidate",i.address,target)
            return s
        s=old.copy()
        try:
            _,writes=i.regs_access()
            for r in writes: s.pop(reg(i.reg_name(r)),None)
        except Exception:
            return {}
        if len(ops)<2 or ops[0].type!=ARM64_OP_REG:
            return s
        dest=reg(i.reg_name(ops[0].reg))
        v=None
        if m in ("mov","movz"):
            v=val(i,ops[1],old)
            if v and v[0]=="object" and not i.reg_name(ops[0].reg).startswith("x"):
                v=None
        elif m in ("ldr","ldur","ldrb","ldurb","ldrh","ldurh","ldrsw","ldrsh","ldursh"):
            a=mem(i,ops[1],old)
            if a: v=("field_read",a[0],a[1],i.address)
        if v is not None and re.fullmatch(r"x[0-9]+",dest):
            s[dest]=v
        return s
    def successors(i):
        m=i.mnemonic
        if m in ("ret","br","eret","brk"): return []
        if m=="b" or m.startswith("b.") or m in ("cbz","cbnz","tbz","tbnz"):
            if not i.operands or i.operands[-1].type!=ARM64_OP_IMM: return []
            t=i.operands[-1].imm
            return [t] if m=="b" else [t,i.address+4]
        return [i.address+4]
    while q:
        pc=q.popleft();steps+=1
        if steps>50000: raise ValueError("provenance convergence limit")
        state=transfer(bypc[pc],states[pc])
        for nxt in successors(bypc[pc]):
            if nxt not in bypc: continue
            joined={k:v for k,v in states[nxt].items() if state.get(k)==v} if nxt in states else state
            if nxt not in states or joined!=states[nxt]:
                states[nxt]=joined;q.append(nxt)
    accesses=[];calls=[];comparisons=[]
    for pc,s in sorted(states.items()):
        i=bypc[pc];m,ops=i.mnemonic,i.operands
        if m=="bl" and ops and ops[0].type==ARM64_OP_IMM:
            target=ops[0].imm
            calls.append(dict(site=pc,target=target,aliases=named.get(target,[]),
                register_origins={k:v for k,v in s.items() if re.fullmatch(r"x[0-7]",k)}))
        if m in ("cmp","cmn","tst","cbz","cbnz","tbz","tbnz"):
            values=[val(i,o,s) for o in ops]
            if any(v and v[0]=="field_read" for v in values):
                nxt=bypc.get(pc+4)
                comparisons.append(dict(site=pc,operation=m,operands=values,next_branch=nxt.mnemonic if nxt and nxt.mnemonic.startswith("b.") else None))
        if len(ops)>=2 and ops[-1].type==ARM64_OP_MEM and m.startswith(("ldr","ldur","str","stur","stp","ldp")):
            a=mem(i,ops[-1],s)
            if a:
                accesses.append(dict(site=pc,operation=m,object=a[0],offset=a[1],
                    source_origins=[val(i,o,s) for o in ops[:-1]] if m.startswith("st") else []))
    return dict(accesses=accesses,calls=calls,comparisons=comparisons,reachable_instructions=len(states))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mapping",type=Path,required=True);p.add_argument("--generator",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path);g.add_argument("--public-pinned",action="store_true")
    a=p.parse_args();root=a.source.resolve() if a.source else None
    raw,_=fetch("metadata",root);meta=bind(raw);nso=NSO(load(root));nso.dynamic()
    prior=json.loads(a.generator.read_text(encoding="utf-8"))
    typ,=[t for t in prior["metadata_fields"] if t["namespace"]=="Pml.PokePara" and t["type_name"]=="InitialSpec"]
    candidates=offset_candidates(nso,meta["type_count"],typ)
    mapping=json.loads(a.mapping.read_text(encoding="utf-8"))
    module,=mapping["candidates"];names=all_method_names(raw,meta)
    named={}
    if set(names)!=set(range(1,module["method_count"]+1)):
        raise ValueError("method RID coverage")
    for rid,m in names.items():
        ptr=nso.ptr(module["method_table_rva"]+8*(rid-1))
        if ptr:
            named.setdefault(ptr,[]).append(m["type_name"]+"."+m["name"])
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    windows=[]
    for rva,initial in ((FIX,{"x0":("object","pFixSpec"),"x1":("object","spec")}),
                        (INIT,{"x0":("object","coreData"),"x1":("object","spec")})):
        w,=[x for x in prior["children"] if x["rva"]==rva]
        code=nso.read(rva,w["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=w["sha256"]:
            raise ValueError("window identity")
        ins=list(md.disasm(code,rva))
        if len(ins)*4!=len(code): raise ValueError("decode coverage")
        windows.append(dict(rva=rva,sha256=w["sha256"],**provenance(ins,rva,initial,named)))
    report=dict(field_offset_candidates=candidates,anchor_count=len(ANCHORS),windows=windows,
        exact_runtime_layout_verified=False,full_rng_semantics_verified=False)
    with a.output.open("x",encoding="utf-8") as f: json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":
    main()
