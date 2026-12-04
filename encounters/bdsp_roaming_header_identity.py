"""Resolve native header metadata and retain serializer evidence separately from PB8.

No original Pokemon data is read or written. Registered offsets are managed
layout candidates, not automatically offsets of an exported PB8 byte array.
"""
import argparse
import json
from pathlib import Path
import struct
from bdsp_roaming_save_identity import cross_image_entries,inspect,names_at
from bdsp_save_payload_callers import describe_type
from bdsp_roaming_signature_audit import signature

OWNERS={"CoreDataHeader","CoreData","CoreParam","Accessor"}
NAMESPACE="Pml.PokePara"

def field_rows(nso,raw,meta,reg):
    name=names_at(raw)
    to,ts=struct.unpack_from("<II",raw,160);fo,fs=struct.unpack_from("<II",raw,96)
    if ts!=meta["type_count"]*92 or fs%12:raise ValueError("metadata bounds")
    rows=[]
    for ti in range(meta["type_count"]):
        p=to+92*ti;tn,ns=map(name,struct.unpack_from("<II",raw,p))
        if ns!=NAMESPACE or tn not in OWNERS:continue
        first=struct.unpack_from("<i",raw,p+36)[0];count=struct.unpack_from("<H",raw,p+72)[0]
        if count and not 0<=first<=fs//12-count:raise ValueError("field range")
        ptr=nso.ptr(reg["field_offset_table"]+8*ti)
        offsets=struct.unpack("<"+"i"*count,nso.read(ptr,count*4)) if count else ()
        fields=[]
        for j,off in enumerate(offsets):
            ni,typ,tok=struct.unpack_from("<IiI",raw,fo+12*(first+j))
            if tok>>24!=4:raise ValueError("field token")
            desc=describe_type(nso,raw,meta,reg,typ)
            _,bits=struct.unpack("<QI",nso.read(desc["entry_rva"],12))
            fields.append(dict(name=name(ni),token=tok,offset_candidate=off,
                is_static=bool(bits&0x10),type=desc))
        size_ptr=nso.ptr(reg["type_size_table"]+8*ti)
        sizes=list(struct.unpack("<4I",nso.read(size_ptr,16))) if size_ptr else None
        rows.append(dict(owner=tn,namespace=ns,definition_index=ti,fields=fields,registered_size_words=sizes))
    if not {"CoreDataHeader","CoreParam","Accessor"}<={r["owner"] for r in rows}:
        raise ValueError("header metadata identity")
    return rows

def audit(nso,raw,meta,reg,modules,storage):
    if not storage["local_storage_roundtrip_verified"] or storage["matched"]!=18 or storage["array_selection_matches"]!=8:
        raise ValueError("unaccepted accessor storage evidence")
    rows=field_rows(nso,raw,meta,reg)
    entries,images,skipped=cross_image_entries(nso,raw,meta,modules)
    if skipped or len(images)!=45:raise ValueError("module coverage")
    selected={}
    for pc,aliases in entries.items():
        matches=[a for a in aliases if a["namespace"]==NAMESPACE and
            (a["owner"]=="CoreDataHeader" or a["owner"] in OWNERS and
             any(k in a["name"].lower() for k in ("personalrnd","serialize","deserialize","coredata","dataheader")))]
        if matches:selected[pc]=matches
    if not selected or len(selected)>256:raise ValueError("header method budget")
    windows=inspect(nso,entries,selected,limit=1024)
    for w in windows:
        w["signatures"]=[signature(raw,a) for a in selected[w["root"]]]
    return dict(schema="BDSP.RoamingHeaderIdentity.V1",types=rows,
        header_methods=[dict(root=w["root"],aliases=w["aliases"],signatures=w["signatures"],
            sha256=w["sha256"],window_bytes=w["window_bytes"],instructions=w["instructions"],calls=w["calls"]) for w in windows],
        native_accessor_storage_supported=True,managed_metadata_offsets_only=True,
        pb8_export_layout_verified=False,stored_seed_to_pkhex_ec_verified=False,actual_save_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("fields","modules","storage","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");nso=NSO(load(None));nso.dynamic()
    reg,=read(a.fields)["field_offset_candidates"]
    result=audit(nso,raw,bind(raw),reg,read(a.modules),read(a.storage))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(schema=result["schema"],types=result["types"],
        header_methods=[dict(root=w["root"],aliases=w["aliases"],sha256=w["sha256"],
            instructions=w["instructions"] if any(a["owner"]=="CoreDataHeader" for a in w["aliases"]) else w["instructions"][:24],
            calls=w["calls"]) for w in result["header_methods"]],
        pb8_export_layout_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":main()
