"""Read-only native layout evidence and lossless synthetic MV_POKE_DATA codec.

The 32-byte value-type payload is an in-memory reference, not a disk format.
No original save file is read or written.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
from collections import defaultdict

OFFSETS={"ZoneIDIndex":0,"RndSeed":4,"MonsNo":12,"Hp":16,"Lv":20,"Sick":24,"EncountStatus":28}
FORMATS={0x04:"b",0x05:"B",0x06:"h",0x07:"H",0x08:"i",0x09:"I",0x0a:"q",0x0b:"Q"}
FIELD_KINDS={"ZoneIDIndex":0x08,"RndSeed":0x0b,"MonsNo":0x09,"Hp":0x09,"Lv":0x05,"Sick":0x09,"EncountStatus":0x05}
STRIDE=32
ARRAY_HEADER=32

def contract(record,kind_by_index):
    if record["definition_index"]!=5228 or record["name"]!="MV_POKE_DATA" or record["namespace"]!="DPData":
        raise ValueError("record identity")
    if record["size_words"][:2]!=[48,32]:
        raise ValueError("record size drift")
    fields={}
    occupied=set()
    for f in record["fields"]:
        name=f["name"];off=f["offset_candidate"]-16
        if OFFSETS.get(name)!=off or name in fields:
            raise ValueError("field layout drift")
        kind=kind_by_index[f["type_index"]]
        if kind!=FIELD_KINDS[name]:raise ValueError("pinned scalar kind drift")
        fmt=FORMATS.get(kind)
        if fmt is None:raise ValueError("unsupported scalar kind")
        width=struct.calcsize("<"+fmt)
        span=set(range(off,off+width))
        if off<0 or off+width>STRIDE or occupied&span:
            raise ValueError("overlapping or out-of-range field")
        occupied|=span
        fields[name]=dict(offset=off,kind=kind,format=fmt,width=width,type_index=f["type_index"])
    if set(fields)!=set(OFFSETS) or fields["EncountStatus"]["width"]!=1:
        raise ValueError("field coverage drift")
    return fields

def decode(payload,fields):
    if len(payload)!=STRIDE:raise ValueError("record length")
    return {name:struct.unpack_from("<"+f["format"],payload,f["offset"])[0] for name,f in fields.items()}

def patch(payload,changes,fields):
    if len(payload)!=STRIDE or not set(changes)<=set(fields):raise ValueError("record patch")
    out=bytearray(payload)
    for name,value in changes.items():
        if type(value) is not int:raise ValueError("noninteger value")
        f=fields[name]
        struct.pack_into("<"+f["format"],out,f["offset"],value)
    return bytes(out)

def native_array_replay(nso,save,fields):
    from bdsp_native_rng_replay import OBJ,execute
    from bdsp_roaming_lifecycle_reference import event_add_permitted
    root=32543168
    w,=[w for w in save["windows"] if w["rva"]==root]
    code=nso.read(root,w["window_bytes"])
    if hashlib.sha256(code).hexdigest()!=w["sha256"]:raise ValueError("predicate window hash")
    ops={i["site"]:(i["operation"],i["operands"]) for i in w["operands"]}
    if ops.get(32543292)!=("add","x8, x8, x9, lsl #5") or ops.get(32543296)!=("ldrb","w8, [x8, #0x3c]"):
        raise ValueError("native index/field anchor drift")
    rows=[]
    for index in range(3):
        for status in (0,1,2,3,255):
            payloads=[patch(bytes(STRIDE),{"EncountStatus":3 if status!=3 else 1},fields) for _ in range(3)]
            payloads[index]=patch(payloads[index],{"EncountStatus":status},fields)
            obj=bytes(ARRAY_HEADER)+b"".join(payloads)
            r,after=execute({root:code},32543292,obj,(0,0,0),
                extra_registers={"x8":OBJ,"x9":index},stop_before=32543312,
                capture_object_reads=True,entry_stack_bytes=0x70)
            want=ARRAY_HEADER+STRIDE*index+OFFSETS["EncountStatus"]
            if (r["status"]!="reached_boundary" or r["return_u32"]!=int(event_add_permitted(status))
                    or not any(x["offset"]==want and x["width"]==1 for x in r["object_reads"])
                    or after!=obj):raise ValueError("native indexed predicate mismatch")
            rows.append(dict(index=index,status=status,offset=want,result=r["return_u32"]))
    return dict(matched=len(rows),expected=15,cases=rows,synthetic_inputs=True)

def owner_inventory(nso,raw,registration,names,module,layout,save):
    from bdsp_roaming_save_provenance import direct_refs,owner_of
    owner,=[o for o in layout["encounter_owner_fields"] if o["name"]=="SaveData" and o["field"]=="enc_sv_data"]
    to,_=struct.unpack_from("<II",raw,160);fo,_=struct.unpack_from("<II",raw,96)
    first=struct.unpack_from("<i",raw,to+owner["definition_index"]*92+36)[0]
    count=struct.unpack_from("<H",raw,to+owner["definition_index"]*92+72)[0]
    ordinal,=[i for i in range(count) if struct.unpack_from("<I",raw,fo+(first+i)*12+8)[0]==owner["token"]]
    row=nso.ptr(registration["field_offset_table"]+8*owner["definition_index"])
    offset=struct.unpack("<i",nso.read(row+4*ordinal,4))[0]
    if offset!=600:raise ValueError("SaveData.enc_sv_data offset drift")
    entries=defaultdict(list)
    for rid,m in names.items():
        ptr=nso.ptr(module["method_table_rva"]+8*(rid-1))
        if ptr and nso.in_text(ptr):entries[ptr].append(m)
    getter_root=47130688
    getter_aliases=entries[getter_root]
    if not any(m["name"]=="get_Enc_SV_Data" for m in getter_aliases):raise ValueError("getter identity")
    getter_owners={(m["namespace"],m["type_name"]) for m in getter_aliases}
    selected={pc:[m for m in ms if (m["type_name"]=="SaveData" or
                (m["namespace"],m["type_name"]) in getter_owners or
                re.search(r"SaveData|SaveManager|SaveSystem|SaveWork|SaveFile",m["type_name"],re.I)) and
                re.search(r"save|load|serializ|deserializ|read|write|copy|pack|enc_sv_data",m["name"],re.I)]
              for pc,ms in entries.items()}
    selected={pc:ms for pc,ms in selected.items() if ms}
    if len(selected)>1024:raise ValueError("save owner candidate budget")
    seg=nso.segments[0];starts=sorted(entries)
    refs=list(direct_refs(seg["data"],seg["rva"],set(selected)))
    for r in refs:r["owner_candidate"]=owner_of(r["site"],starts,entries)
    getter=[w for w in save["windows"] if w["rva"]==47130688]
    return dict(owner=owner|{"offset_candidate":offset},getter_aliases=getter_aliases,methods=[dict(rva=pc,aliases=ms) for pc,ms in sorted(selected.items())],
                refs=refs,getter_windows=[dict(rva=w["rva"],sha256=w["sha256"],operands=w["operands"]) for w in getter],
                disk_serialization_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    from bdsp_native_call_windows import all_method_names
    from bdsp_roaming_record_layout import type_entry
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("layout","fields","save","mapping","output"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    layout,save=read(a.layout),read(a.save)
    registration,=read(a.fields)["field_offset_candidates"]
    module,=read(a.mapping)["candidates"]
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    table=registration["preceding_pairs"][-2]["pointer"]
    count=registration["preceding_pairs"][-2]["count"]
    kinds={}
    for f in layout["record"]["fields"]:
        i=f["type_index"]
        if not 0<=i<count:raise ValueError("type index")
        kinds[i]=type_entry(nso,nso.ptr(table+i*8),meta["type_count"])["kind"]
    fields=contract(layout["record"],kinds)
    replay=native_array_replay(nso,save,fields)
    owner=owner_inventory(nso,raw,registration,all_method_names(raw,meta),module,layout,save)
    result=dict(schema="BDSP.RoamingSaveDataCore.V1",fields=fields,stride=STRIDE,
                array_header_candidate=ARRAY_HEADER,native_array_replay=replay,save_owner=owner,
                disk_serialization_verified=False,actual_save_roundtrip_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(fields=fields,stride=STRIDE,native_array_replay=replay,
          owner=owner["owner"],getter_aliases=owner["getter_aliases"],
          owner_method_count=len(owner["methods"]),owner_methods=owner["methods"][:100],owner_ref_count=len(owner["refs"]),
          disk_serialization_verified=False),sort_keys=True),flush=True)

if __name__=="__main__":main()
