"""Bounded original Marshal wrapper and SaveSystem call graph audit.
No serialized offsets or live pointer identity are inferred.
"""
import argparse
import hashlib
import json
from pathlib import Path
from collections import deque
from bisect import bisect_right
from bdsp_roaming_save_identity import cross_image_entries,inspect
from bdsp_roaming_marshal_inventory import anchored_call,NS
from bdsp_roaming_global_slot_xref import adrp_page,ldr64
import struct

ROOTS={36465296:"DestroyStructure",36465664:"PtrToStructure",36466256:"SizeOf",36466272:"StructureToPtr"}
CCTOR=31326672
HASH=47103984

def check_prior(prior):
    inv=prior["inventory"]
    found={m["rva"]: {a["name"] for a in m["aliases"]} for m in inv["marshal_methods"]}
    if any(name not in found.get(pc,set()) for pc,name in ROOTS.items()):
        raise ValueError("Marshal entry identity drift")
    rows={w["root"]:w for w in inv["save_related_windows"]}
    for pc,site in ((CCTOR,31326820),(HASH,47104196)):
        anchored_call(rows[pc],site,36466256,"Marshal","SizeOf",NS)
    if not any(a["owner"]=="SaveSystem" and a["name"]==".cctor" for a in rows[CCTOR]["aliases"]):
        raise ValueError("SaveSystem owner drift")
    return rows

def edges(instructions,start,end):
    out=[]
    for i in instructions:
        op=i["operation"];args=i["operands"];pc=i["site"]
        if op in ("bl","b") and args.startswith("#0x"):
            target=int(args[1:],16)
            if op=="bl" or not start<=target<end:
                out.append(dict(site=pc,target=target,operation=op))
        elif op in ("blr","br"):
            out.append(dict(site=pc,operation=op,operands=args))
    return out

def raw_window(nso,entries,starts,root,limit=256):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    seg=nso.segments[0];i=bisect_right(starts,root)
    end=starts[i] if i<len(starts) else seg["rva"]+seg["size"]
    size=min(limit,end-root,seg["rva"]+seg["size"]-root)
    if size<=0 or size%4:raise ValueError("raw window bounds")
    code=nso.read(root,size)
    ins=[dict(site=x.address,operation=x.mnemonic,operands=x.op_str) for x in Cs(CS_ARCH_ARM64,CS_MODE_ARM).disasm(code,root)]
    # A first return/tail jump is a local boundary candidate only.
    for j,x in enumerate(ins):
        if x["operation"] in ("ret","br","b","eret","brk"):
            ins=ins[:j+1];break
    return dict(root=root,window_bytes=size,sha256=hashlib.sha256(code).hexdigest(),
                aliases=entries.get(root,[]),instructions=ins,
                function_boundary_verified=False)

def slot_candidates(nso,row):
    code=nso.read(row["root"],row["window_bytes"])
    words=list(struct.iter_unpack("<I",code));out=[]
    for i,(word,) in enumerate(words):
        a=adrp_page(word,row["root"]+4*i)
        if a is None:continue
        page,reg=a
        for j in range(i+1,min(i+5,len(words))):
            b=ldr64(words[j][0])
            if b and b[1]==reg:
                slot=page+b[2]
                try:cell=nso.ptr(slot)
                except (ValueError,struct.error):continue
                if cell:out.append(dict(adrp=row["root"]+4*i,load=row["root"]+4*j,slot=slot,cell=cell))
    return out

def graph(nso,entries,prior):
    rows=check_prior(prior);starts=sorted(entries)
    owners={pc for pc,aa in entries.items() if any(a["owner"]=="SaveSystem" and a["namespace"]=="Dpr.NX" for a in aa)}
    if CCTOR not in owners or len(owners)>128:raise ValueError("SaveSystem method budget")
    system=inspect(nso,entries,owners,limit=8192)
    roots={w["root"]:w for w in prior["inventory"]["marshal_windows"]+system+[rows[HASH]]}
    discovered={};queue=deque((pc,0) for pc in sorted(roots));seen=set()
    while queue:
        pc,depth=queue.popleft()
        if pc in seen:continue
        seen.add(pc)
        if len(seen)>4096:raise ValueError("wrapper traversal budget")
        row=roots.get(pc)
        if row is None:
            row=raw_window(nso,entries,starts,pc)
        es=edges(row["instructions"],pc,pc+row["window_bytes"])
        discovered[pc]=dict(root=pc,depth=depth,aliases=row["aliases"],sha256=row["sha256"],
                            window_bytes=row["window_bytes"],instructions=row["instructions"],edges=es)
        # Keep every edge, but expand only wrapper descendants two hops.
        if depth<2 and (pc in ROOTS or depth>0):
            for e in es:
                target=e.get("target")
                if target is not None and nso.in_text(target) and target%4==0:
                    queue.append((target,depth+1))
    return dict(save_system_methods=[dict(root=w["root"],aliases=w["aliases"],edges=discovered[w["root"]]["edges"]) for w in system],
                cctor_slot_candidates=slot_candidates(nso,roots[CCTOR]),
                windows=list(discovered.values()),indirect_calls_resolved=False,
                native_disk_offsets_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("inventory","modules","output"):p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");nso=NSO(load(None));nso.dynamic()
    entries,modules,skipped=cross_image_entries(nso,raw,bind(raw),read(a.modules))
    if skipped or len(modules)!=45:raise ValueError("module coverage")
    result=dict(schema="BDSP.RoamingMarshalGraph.V1",**graph(nso,entries,read(a.inventory)))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(save_system_methods=result["save_system_methods"],
        cctor_slot_candidates=result["cctor_slot_candidates"],
        wrapper_windows=[dict(root=w["root"],aliases=w["aliases"],edges=w["edges"]) for w in result["windows"] if w["root"] in ROOTS or w["depth"]>0],
        window_count=len(result["windows"]),native_disk_offsets_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":main()
