"""Focus native evidence on payload field +0x820 and EncountResult +0x48.
Registered offsets, bounded local definitions and runtime identity stay separate.
"""
import argparse
import json
from pathlib import Path
import re
import struct
from bdsp_roaming_save_identity import cross_image_entries,inspect,names_at
from bdsp_versioned_save_reference import reaching_defs
from bdsp_save_payload_callers import describe_type,byte_array,trace_origin

SAVE_ROOTS={47103868:47103876,47105164:47105172}
CTOR=26946672
CTOR_STORE=26946932
FOCUS=re.compile(r"save|load|serial|binary|buffer|byte|data|init|\.ctor|\.cctor",re.I)

def field_inventory(nso,raw,meta,reg):
    name=names_at(raw);to,ts=struct.unpack_from("<II",raw,160);fo,fs=struct.unpack_from("<II",raw,96)
    if ts!=meta["type_count"]*92 or fs%12:raise ValueError("metadata layout")
    table=reg["preceding_pairs"][-2]["pointer"];count=reg["preceding_pairs"][-2]["count"]
    rows=[]
    for ti in range(meta["type_count"]):
        p=to+92*ti;n,ns=map(name,struct.unpack_from("<II",raw,p))
        start=struct.unpack_from("<i",raw,p+36)[0];nf=struct.unpack_from("<H",raw,p+72)[0]
        if not nf:continue
        if not 0<=start<=fs//12-nf:raise ValueError("field bounds")
        ptr=nso.ptr(reg["field_offset_table"]+ti*8)
        if not ptr:continue
        offsets=struct.unpack("<"+"i"*nf,nso.read(ptr,nf*4))
        for j,off in enumerate(offsets):
            if off!=0x820 and not (ti==11072 and off==0x48):continue
            ni,typ,tok=struct.unpack_from("<IiI",raw,fo+12*(start+j))
            if not 0<=typ<count:raise ValueError("field type bounds")
            _,bits=struct.unpack("<QI",nso.read(nso.ptr(table+8*typ),12))
            kind=(bits>>16)&255
            if off==0x820 and kind!=0x1d:continue
            t=describe_type(nso,raw,meta,reg,typ)
            if off==0x820 and not byte_array(t):continue
            rows.append(dict(owner=n,namespace=ns,definition_index=ti,field=name(ni),offset=off,
                token=tok,is_static=bool(bits&0x10),type=t))
    return rows

def accesses(row,offset):
    pattern=re.compile(r"\[(x\d+), #"+hex(offset)+r"\]")
    out=[]
    for i in row["instructions"]:
        op=i["operation"];m=pattern.search(i["operands"])
        if m and op.startswith(("ldr","ldur","str","stur","ldp","stp")):
            out.append(i|dict(base_register=m[1],kind="write" if op.startswith(("str","stur","stp")) else "read"))
    return out

def origins(nso,row,site,regs):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    ins=list(md.disasm(nso.read(row["root"],row["window_bytes"]),row["root"]))
    ops={i.address:(i.mnemonic,i.op_str) for i in ins}
    if site not in ops:raise ValueError("origin site absent")
    cache={}
    def defs(r,at):
        if r not in cache:cache[r]=reaching_defs(ins,row["root"],r)
        return cache[r].get(at)
    return {r:trace_origin(ops,defs,{c["site"]:[c] for c in row["calls"]},r,site) for r in regs}

def evidence(nso,entries,fields,payload,native):
    if native["index_field"]["definition_index"]!=11072:raise ValueError("index identity drift")
    own={(f["owner"],f["namespace"]) for f in fields if f["offset"]==0x820}
    roots={pc for pc,aa in entries.items() if any((a["owner"],a["namespace"]) in own|{("PlayerWork",""),("SaveSystem","Dpr.NX")} and FOCUS.search(a["name"]) for a in aa)}
    # Derive the operation roots from prior actual callsites, not guessed offsets.
    saves=[r for r in payload["callers"] if r["target"] in (31323104,31323776) and r.get("owner_candidate") and any(a["name"] in ("CustomSaveOperation","CustomSaveAsyncOperation") for a in r["owner_candidate"]["aliases"])]
    if len(saves)!=2:raise ValueError("custom save call coverage")
    save_roots={r["owner_candidate"]["entry"] for r in saves}
    roots|=save_roots|{CTOR}
    if len(roots)>512:raise ValueError("focused method budget")
    windows={w["root"]:w for w in inspect(nso,entries,roots,limit=8192)}
    result=[]
    for r in saves:
        w=windows[r["owner_candidate"]["entry"]]
        matched=[a for a in accesses(w,0x820) if a["site"] in SAVE_ROOTS.values() and a["operands"]=="x20, [x19, #0x820]"]
        if len(matched)!=1:raise ValueError("payload read anchor drift")
        hit=matched[0]
        result.append(dict(root=w["root"],aliases=w["aliases"],read=hit,save_call=r["site"],
            base_origin=origins(nso,w,hit["site"],["x19"]),
            hash_approaches=[dict(call=c,preceding=[i for i in w["instructions"] if c["site"]-48<=i["site"]<=c["site"]]) for c in w["calls"] if c["target"]==47103984]))
    w=windows[CTOR]
    hit=[a for a in accesses(w,0x48) if a["site"]==CTOR_STORE and a["operands"]=="w8, [x19, #0x48]"]
    if len(hit)!=1:raise ValueError("index constructor anchor drift")
    ctor=dict(root=CTOR,store=hit[0],origins=origins(nso,w,CTOR_STORE,["x8","x19"]),
              preceding=[i for i in w["instructions"] if CTOR_STORE-96<=i["site"]<=CTOR_STORE])
    candidates=[]
    for pc,w in windows.items():
        hits=accesses(w,0x820)
        if hits:candidates.append(dict(root=pc,aliases=w["aliases"],sha256=w["sha256"],accesses=hits))
    return dict(schema="BDSP.RoamingFocusedFields.V1",registered_field_candidates=fields,
        save_read_witnesses=result,focused_payload_accesses=candidates,index_constructor=ctor,
        selected_method_count=len(windows),runtime_identity_verified=False,native_disk_offsets_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("fields","modules","payload","native","output"):p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    entries,modules,skipped=cross_image_entries(nso,raw,meta,read(a.modules))
    if skipped or len(modules)!=45:raise ValueError("module coverage")
    reg,=read(a.fields)["field_offset_candidates"]
    result=evidence(nso,entries,field_inventory(nso,raw,meta,reg),read(a.payload),read(a.native))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
