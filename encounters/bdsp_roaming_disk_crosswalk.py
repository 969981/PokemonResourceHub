"""Cross-check pinned serialized reference against original registered field widths.

Disk offsets remain PKHeX reference evidence, not original Marshal proof.
No save files are created or changed.
"""
import argparse
import json
from pathlib import Path
import struct
from bdsp_roaming_save_data_core import decode
from bdsp_versioned_save_reference import SOURCES,reaching_defs,verify_versioned
from bdsp_roaming_save_identity import cross_image_entries,inspect,names_at
from bdsp_roaming_hash_index_audit import window

ALIASES={"ZoneID":"ZoneIDIndex","Seed":"RndSeed","Species":"MonsNo","HP":"Hp",
         "Level":"Lv","Status":"Sick","Encount":"EncountStatus"}
FORMATS={"int":"i","uint":"I","ulong":"Q","byte":"B"}

def crosswalk(reference,core,layout):
    block=reference["encounter_block"]
    if block!={"save_offset":588156,"size":392}:raise ValueError("reference block drift")
    if layout["encounter"]["size_words"][1]!=block["size"] or core["stride"]!=32:
        raise ValueError("registered size mismatch")
    rows=[]
    for i,record in enumerate(reference["records"]):
        if record["slot"]!=i+1 or record["record_size"]!=32 or record["block_offset"]!=316+i*32:
            raise ValueError("record identity drift")
        if record["save_offset"]!=block["save_offset"]+record["block_offset"]:
            raise ValueError("record offset drift")
        if record["block_offset"]+32>block["size"]:raise ValueError("record bounds")
        seen=set();fields=[]
        for f in record["fields"]:
            key=ALIASES[f["name"]];native=core["fields"][key]
            if key in seen or (f["offset"],f["width"],FORMATS[f["storage_type"]])!=(native["offset"],native["width"],native["format"]):
                raise ValueError("field mismatch")
            if f["save_offset"]!=record["save_offset"]+f["offset"] or f["block_offset"]!=record["block_offset"]+f["offset"]:
                raise ValueError("field reference offset")
            seen.add(key);fields.append(dict(native_name=key,reference_name=f["name"],offset=f["offset"],width=f["width"],save_offset=f["save_offset"]))
        if seen!=set(core["fields"]):raise ValueError("field coverage")
        rows.append(dict(index=i,species=record["species"],save_offset=record["save_offset"],fields=fields))
    if len(rows)!=2:raise ValueError("reference count")
    return rows

def read_reference_records(data,rows,fields):
    if not verify_versioned(data):raise ValueError("invalid checksum")
    return [dict(index=r["index"],fields=decode(data[r["save_offset"]:r["save_offset"]+32],fields)) for r in rows]

def local_sources(nso,entries):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    rows={w["root"]:w for w in inspect(nso,entries,{r for r,_,_ in SOURCES})}
    result=[]
    for root,load,store in SOURCES:
        row=rows[root];ins=list(md.disasm(window(nso,row)[root],root))
        defs=reaching_defs(ins,load,"x22").get(store,frozenset())
        result.append(dict(root=root,aliases=row["aliases"],load=load,store=store,
            local_reaching_definitions=sorted(defs),unique_from_local_entry=defs==frozenset({load}),
            nearby_calls=[c for c in row["calls"] if load-512<=c["site"]<=store],
            before_load=[i for i in row["instructions"] if load-160<=i["site"]<=load],
            indirect_branches=[i for i in row["indirect"] if i["operation"]=="br"],
            entry_reachability_verified=False))
    return result

def candidate_fields(nso,raw,reg,meta):
    name=names_at(raw);to,_=struct.unpack_from("<II",raw,160);fo,fs=struct.unpack_from("<II",raw,96)
    table=reg["preceding_pairs"][-2]["pointer"];count=reg["preceding_pairs"][-2]["count"]
    rows=[]
    for ti in range(meta["type_count"]):
        p=to+ti*92;n,ns=map(name,struct.unpack_from("<II",raw,p))
        if not any(k in n.lower() for k in ("encount","encounter","movepoke","mvpoke","battle")):continue
        start=struct.unpack_from("<i",raw,p+36)[0];nf=struct.unpack_from("<H",raw,p+72)[0]
        if not nf:continue
        if not 0<=start<=fs//12-nf:raise ValueError("field bounds")
        ptr=nso.ptr(reg["field_offset_table"]+ti*8)
        if not ptr:continue
        for j in range(nf):
            if struct.unpack("<i",nso.read(ptr+4*j,4))[0]!=0x48:continue
            ni,typ,tok=struct.unpack_from("<IiI",raw,fo+12*(start+j))
            if not 0<=typ<count:raise ValueError("type bounds")
            _,bits=struct.unpack("<QI",nso.read(nso.ptr(table+8*typ),12))
            if bits&0x10 or (bits>>16)&255 not in (8,9):continue
            rows.append(dict(owner=n,namespace=ns,definition_index=ti,field=name(ni),token=tok,type_index=typ,kind=(bits>>16)&255))
    return rows

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("reference","core","layout","fields","modules","output"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();read=lambda p:json.loads(p.read_text())
    core=read(a.core);reference=read(a.reference)
    rows=crosswalk(reference,core,read(a.layout))
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    reg,=read(a.fields)["field_offset_candidates"]
    entries,modules,skipped=cross_image_entries(nso,raw,meta,read(a.modules))
    if skipped or len(modules)!=45:raise ValueError("module coverage")
    result=dict(schema="BDSP.RoamingDiskCrosswalk.V1",reference_sources=reference["sources"],
        records=rows,field_matches=sum(len(r["fields"]) for r in rows),
        local_sources=local_sources(nso,entries),candidate_fields=candidate_fields(nso,raw,reg,meta),
        native_disk_serialization_verified=False,actual_save_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
