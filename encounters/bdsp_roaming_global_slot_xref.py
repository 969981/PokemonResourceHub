"""Static ARM64 global-slot cross-references and bounded field provenance.

Track only explicit local register dependencies; do not infer live values
or a complete function boundary from nearby metadata entries.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import struct
import re
from bdsp_roaming_save_identity import cross_image_entries
from bdsp_roaming_save_provenance import owner_of

SLOTS={0x4b79518:"PlayerWork",0x4ba0398:"VersionTableClass",0x4bbfcf8:"MarshalTypeHandle"}

def adrp_page(word,pc):
    if word&0x9f000000!=0x90000000:return None
    imm=((word>>5)&0x7ffff)<<2|((word>>29)&3)
    if imm&0x100000:imm-=0x200000
    return (pc&~0xfff)+(imm<<12),word&31

def ldr64(word):
    if word&0xffc00000!=0xf9400000:return None
    return word&31,(word>>5)&31,((word>>10)&0xfff)*8

def page_refs(data,base,slots=SLOTS):
    pages={s&~0xfff for s in slots}
    for i,(word,) in enumerate(struct.iter_unpack("<I",data)):
        pc=base+i*4
        a=adrp_page(word,pc)
        if a is None or a[0] not in pages:continue
        page,reg=a
        # Adjacent or nearby load candidates; subsequent dataflow confirms
        # that the page register has not been overwritten.
        for j in range(1,min(13,len(data)//4-i)):
            b=ldr64(struct.unpack_from("<I",data,(i+j)*4)[0])
            if b and b[1]==reg and page+b[2] in slots:
                yield dict(adrp=pc,load=pc+j*4,slot=page+b[2],base_register=reg,dest_register=b[0])

def trace_block(instructions,ref):
    from capstone.arm64 import ARM64_OP_MEM,ARM64_OP_REG
    def reg(n):return "x"+n[1:] if re.fullmatch(r"[wx]\d+",n) else n
    origins={}
    rows=[];slot_confirmed=False
    for i in instructions:
        ops=i.operands
        m=i.mnemonic
        if i.address==ref["adrp"]:
            origins["x"+str(ref["base_register"])]=("page",ref["slot"]&~0xfff)
            continue
        if m in ("b","br","ret","eret","brk") or m.startswith("b.") or m in ("cbz","cbnz","tbz","tbnz"):
            # Conditional control flow is not a verified block-local path.
            break
        if m in ("bl","blr"):
            origins={k:v for k,v in origins.items() if re.fullmatch(r"x(19|2[0-8])",k)}
            continue
        prev=origins.copy()
        _,writes=i.regs_access()
        for r in writes:origins.pop(reg(i.reg_name(r)),None)
        if len(ops)!=2 or ops[0].type!=ARM64_OP_REG:continue
        dest=reg(i.reg_name(ops[0].reg))
        if m=="mov" and ops[1].type==ARM64_OP_REG and i.reg_name(ops[0].reg).startswith("x"):
            val=prev.get(reg(i.reg_name(ops[1].reg)))
            if val is not None:origins[dest]=val
        elif ops[1].type==ARM64_OP_MEM and not ops[1].mem.index and not i.writeback:
            base=prev.get(reg(i.reg_name(ops[1].mem.base)))
            off=ops[1].mem.disp
            if base is None:continue
            if m=="ldr" and i.reg_name(ops[0].reg).startswith("x"):
                if base[0]=="page" and base[1]+off==ref["slot"] and i.address==ref["load"]:
                    origins[dest]=("slot",ref["slot"]);slot_confirmed=True
                elif base==("slot",ref["slot"]) and off==0:
                    origins[dest]=("class",ref["slot"])
                elif base==("class",ref["slot"]) and off==0xb8:
                    origins[dest]=("static",ref["slot"])
            if base==("static",ref["slot"]):
                rows.append(dict(site=i.address,operation=m,operands=i.op_str,offset=off))
    return slot_confirmed,rows

def audit(nso,entries):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    seg=nso.segments[0];starts=sorted(entries)
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    refs=list(page_refs(seg["data"],seg["rva"]))
    if len(refs)>100000:raise ValueError("reference budget")
    results=[]
    for r in refs:
        pc=r["adrp"]
        size=min(256,seg["rva"]+seg["size"]-pc)
        ins=list(md.disasm(nso.read(pc,size),pc))
        confirmed,fields=trace_block(ins,r)
        results.append(r|dict(slot_name=SLOTS[r["slot"]],slot_load_confirmed=confirmed,
            fields=fields,owner_candidate=owner_of(r["load"],starts,entries)))
    # Exact offset evidence for known class and version table owner only.
    selected=[r for r in results if r["slot_load_confirmed"] and any(
        (r["slot"]==0x4b79518 and f["offset"]==0x84) or
        (r["slot"]==0x4ba0398 and f["offset"]==0) for f in r["fields"])]
    return dict(schema="BDSP.GlobalSlotXref.V1",references=results,selected=selected,
        complete_dataflow_verified=False,live_class_identity_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--modules",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();nso=NSO(load(None));nso.dynamic()
    raw,_=fetch("metadata");entries,modules,skipped=cross_image_entries(nso,raw,bind(raw),json.loads(a.modules.read_text()))
    if skipped or len(modules)!=45:raise ValueError("module coverage")
    result=audit(nso,entries)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    summary={n:dict(candidates=sum(r["slot"]==s for r in result["references"]),
        confirmed=sum(r["slot"]==s and r["slot_load_confirmed"] for r in result["references"])) for s,n in SLOTS.items()}
    print(json.dumps(dict(summary=summary,selected=result["selected"],complete_dataflow_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":main()
