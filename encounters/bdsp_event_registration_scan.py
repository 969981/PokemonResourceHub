"""Find native handler registration references; retain address evidence, not guessed dispatch."""
import argparse
from bisect import bisect_right
from collections import Counter,defaultdict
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

def inspect(nso,raw,meta,mapping):
    module,=mapping["candidates"]
    names=all_method_names(raw,meta)
    count=module["method_count"]
    if set(names)!=set(range(1,count+1)):
        raise ValueError("RID coverage mismatch")
    table=module["method_table_rva"]
    values=[nso.ptr(table+8*i) for i in range(count)]
    if any(v and not nso.in_text(v) for v in values):
        raise ValueError("invalid native entry")
    address_names=defaultdict(list)
    for rid,v in enumerate(values,1):
        if v:
            address_names[v].append(names[rid])
    starts=sorted(address_names)
    handlers={v for v,rows in address_names.items() if any(
        m["type_name"]=="EvDataManager" and m["name"].startswith("EvCmd") for m in rows)}
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    md.detail=True
    results=[]
    for v,aliases in sorted(address_names.items()):
        selected=[m for m in aliases if m["type_name"]=="EvDataManager" and not m["name"].startswith("EvCmd")]
        if not selected:
            continue
        i=bisect_right(starts,v)
        end=starts[i] if i<len(starts) else nso.segments[0]["rva"]+nso.segments[0]["size"]
        length=min(end-v,128*1024)
        refs=[]
        calls=[]
        regs={}
        decoded=0
        for ins in md.disasm(nso.read(v,length),v):
            decoded+=4
            ops=ins.operands
            m=ins.mnemonic
            dest=None
            value=None
            source=None
            # Only propagate explicit straight-line register constants.
            if len(ops)>=2 and ops[0].type==ARM64_OP_REG:
                dest=ins.reg_name(ops[0].reg)
                if m in ("adr","adrp") and ops[1].type==ARM64_OP_IMM:
                    value=ops[1].imm
                    source="pc_relative"
                elif m=="add" and len(ops)==3 and ops[1].type==ARM64_OP_REG and ops[2].type==ARM64_OP_IMM:
                    base=regs.get(ins.reg_name(ops[1].reg))
                    if base is not None:
                        shift=ops[2].shift.value
                        value=base+(ops[2].imm<<shift)
                        source="pc_relative_add"
                elif m=="ldr" and dest.startswith("x"):
                    addr=None
                    if ops[1].type==ARM64_OP_MEM and not ops[1].mem.index and not ins.writeback:
                        base=regs.get(ins.reg_name(ops[1].mem.base))
                        if base is not None:
                            addr=base+ops[1].mem.disp
                    elif ops[1].type==ARM64_OP_IMM:
                        addr=ops[1].imm
                    if addr is not None:
                        try:
                            value=nso.ptr(addr)
                            source="relocation_load" if addr in nso.reloc else "file_pointer_load"
                        except (ValueError,struct.error):
                            pass
                elif m=="mov" and ops[1].type==ARM64_OP_REG:
                    value=regs.get(ins.reg_name(ops[1].reg))
                    source="register_copy"
            try:
                _,writes=ins.regs_access()
                for r in writes:
                    n=ins.reg_name(r)
                    regs.pop(n,None)
                    if n.startswith("w") and n[1:].isdigit():
                        regs.pop("x"+n[1:],None)
                    elif n.startswith("x") and n[1:].isdigit():
                        regs.pop("w"+n[1:],None)
            except Exception:
                regs.clear()
            if dest is not None and value is not None:
                regs[dest]=value
                if value in handlers and source!="register_copy":
                    refs.append(dict(site=ins.address,target=value,kind=source,
                                     handlers=[x["name"] for x in address_names[value] if x["type_name"]=="EvDataManager"]))
            if m=="bl" and len(ops)==1 and ops[0].type==ARM64_OP_IMM:
                target=ops[0].imm
                if target in address_names:
                    calls.append(dict(site=ins.address,target=target,aliases=[x["type_name"]+"."+x["name"] for x in address_names[target]]))
            # Do not propagate constants across branch/call boundaries.
            if m in ("b","br","bl","blr","ret","cbz","cbnz","tbz","tbnz") or m.startswith("b."):
                regs.clear()
        results.append(dict(methods=selected,rva=v,window_bytes=length,decoded_bytes=decoded,handler_references=refs,direct_calls=calls,boundary_verified=False))
    results.sort(key=lambda x:(-len({r["target"] for r in x["handler_references"]}),x["rva"]))
    return dict(handler_entry_count=len(handlers),scanned_methods=len(results),windows=results,dispatch_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path)
    g.add_argument("--public-pinned",action="store_true")
    p.add_argument("--mapping",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root=a.source.resolve() if a.source else None
    out=a.output.resolve()
    hub=Path(__file__).resolve().parent.parent
    if out.exists() or any(r in (out,*out.parents) for r in (root,hub) if r is not None):
        raise ValueError("new output must be outside Hub/source")
    raw,_=fetch("metadata",root)
    nso=NSO(load(root))
    nso.dynamic()
    report=inspect(nso,raw,bind(raw),json.loads(a.mapping.read_text(encoding="utf-8")))
    with out.open("x",encoding="utf-8") as f:
        json.dump(report,f)
    print(json.dumps(dict(handler_entry_count=report["handler_entry_count"],scanned_methods=report["scanned_methods"],
        candidates=[dict(methods=w["methods"],rva=w["rva"],decoded_bytes=w["decoded_bytes"],handler_reference_count=len(w["handler_references"]),
                         distinct_handler_targets=len({x["target"] for x in w["handler_references"]}),
                         direct_call_count=len(w["direct_calls"])) for w in report["windows"][:25]],
        dispatch_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":
    main()
