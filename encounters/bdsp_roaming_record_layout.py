"""Resolve original roaming array element and metadata save owner candidates.

Static registered object layout only; never equate object offsets with disk offsets.
"""
import argparse
import json
from pathlib import Path
import re
import struct
from collections import defaultdict
from bdsp_roaming_save_provenance import direct_refs, owner_of

def call_live_ins(window, start, end):
    """Seed only explicit simple memory bases in the short call approach."""
    from bdsp_native_rng_replay import OBJ
    rows = [i for i in window["operands"] if start <= i["site"] < end]
    bases = {}
    for i in rows:
        if i["operation"] not in ("ldr","ldrb","ldrh","ldur","ldrsw"):
            continue
        m = re.fullmatch(r"[^,]+, \[(x(?:8|19|2[0-8])),?\s*(?:#(0x[0-9a-f]+|[0-9]+))?\]", i["operands"])
        if m and (not m[2] or int(m[2],0)+8 <= 512):
            base = m[1]
            # Do not override a base produced by an earlier instruction.
            if not any(re.match(r"(?:x|w)"+base[1:]+r"(?:,|$)", j["operands"])
                       for j in rows if j["site"] < i["site"]):
                bases[base] = OBJ
    return bases, rows

def type_entry(nso, address, type_count):
    data,bits=struct.unpack("<QI",nso.read(address,12))
    kind=(bits>>16)&255
    row=dict(entry_rva=address,kind=kind)
    if kind in (0x11,0x12) and data<type_count:
        row["definition_index"]=data
    if kind==0x1d:
        element=nso.ptr(address)
        if element==address or not element:
            raise ValueError("invalid SZARRAY element pointer")
        elem_data,elem_bits=struct.unpack("<QI",nso.read(element,12))
        elem_kind=(elem_bits>>16)&255
        if elem_kind not in (0x11,0x12) or elem_data>=type_count:
            raise ValueError("unsupported array element type")
        row["element"]=dict(entry_rva=element,kind=elem_kind,definition_index=elem_data)
    return row

def metadata_layout(nso,raw,meta,registration):
    so,ss=struct.unpack_from("<II",raw,24)
    to,ts=struct.unpack_from("<II",raw,160)
    fo,fs=struct.unpack_from("<II",raw,96)
    nt=meta["type_count"]
    if ts!=nt*92 or fs%12:raise ValueError("metadata layout")
    strings=raw[so:so+ss]
    def name(i):
        if not 0<=i<len(strings):raise ValueError("name range")
        end=strings.find(b"\0",i)
        if end<0:raise ValueError("name termination")
        return strings[i:end].decode("utf-8")
    table=registration["preceding_pairs"][-2]["pointer"]
    count=registration["preceding_pairs"][-2]["count"]
    def resolve(index):
        if not 0<=index<count:raise ValueError("type index range")
        ptr=nso.ptr(table+index*8)
        if not ptr:raise ValueError("null type pointer")
        return type_entry(nso,ptr,nt)
    def layout(ti):
        p=to+ti*92
        n,ns=map(name,struct.unpack_from("<II",raw,p))
        first=struct.unpack_from("<i",raw,p+36)[0]
        num=struct.unpack_from("<H",raw,p+72)[0]
        if num and not 0<=first<=fs//12-num:raise ValueError("field range")
        ptr=nso.ptr(registration["field_offset_table"]+ti*8)
        fields=[]
        for ord in range(num):
            ni,typ,tok=struct.unpack_from("<IiI",raw,fo+12*(first+ord))
            off=struct.unpack("<i",nso.read(ptr+ord*4,4))[0]
            fields.append(dict(name=name(ni),type_index=typ,token=tok,offset_candidate=off))
        sz=nso.ptr(registration["type_size_table"]+ti*8)
        return dict(definition_index=ti,name=n,namespace=ns,fields=fields,
                    size_words=list(struct.unpack("<IIII",nso.read(sz,16))) if sz else [])
    enc=layout(5231)
    f,=[f for f in enc["fields"] if f["name"]=="MovePokeData"]
    if f["type_index"]!=48066 or f["offset_candidate"]!=80:raise ValueError("roaming field drift")
    out=dict(encounter=enc,field_type_index=48066,serialized_layout_verified=False)
    try:
        typ=resolve(48066)
        out["registered_type"]=typ
        element=typ.get("element",typ).get("definition_index")
        if element is not None:out["record"]=layout(element)
    except (ValueError,struct.error) as exc:out["resolution_error"]=str(exc)
    # Match direct field type pointers that reference the encounter object.
    matching=set()
    for index in range(count):
        try:
            ptr=nso.ptr(table+8*index)
            if ptr:
                data,bits=struct.unpack("<QI",nso.read(ptr,12))
                if (bits>>16)&255 in (0x11,0x12) and data==5231:matching.add(index)
        except (ValueError,struct.error):continue
    owners=[]
    for ti in range(nt):
        p=to+ti*92
        first=struct.unpack_from("<i",raw,p+36)[0]
        num=struct.unpack_from("<H",raw,p+72)[0]
        if not num:continue
        if not 0<=first<=fs//12-num:raise ValueError("owner field range")
        for j in range(first,first+num):
            ni,typ,tok=struct.unpack_from("<IiI",raw,fo+j*12)
            if typ in matching:
                n,ns=map(name,struct.unpack_from("<II",raw,p))
                owners.append(dict(definition_index=ti,name=n,namespace=ns,field=name(ni),type_index=typ,token=tok))
    out["encounter_owner_fields"]=owners
    return out

def getter_callers(nso,names,module):
    entries=defaultdict(list)
    for rid,m in names.items():
        ptr=nso.ptr(module["method_table_rva"]+8*(rid-1))
        if ptr and nso.in_text(ptr):entries[ptr].append(m)
    starts=sorted(entries);seg=nso.segments[0]
    root=47130688
    if not any(m["name"]=="get_Enc_SV_Data" for m in entries[root]):raise ValueError("getter drift")
    first=list(direct_refs(seg["data"],seg["rva"],{root}))
    for r in first:r["owner_candidate"]=owner_of(r["site"],starts,entries)
    candidates={r["owner_candidate"]["entry"] for r in first if r["owner_candidate"]}
    candidates.discard(root)
    if len(candidates)>256:raise ValueError("getter caller budget")
    second=list(direct_refs(seg["data"],seg["rva"],candidates))
    for r in second:r["owner_candidate"]=owner_of(r["site"],starts,entries)
    return dict(getter=root,first_hop=first,second_hop=second,function_boundary_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    from bdsp_native_call_windows import all_method_names
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("fields","mapping","output"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    registration,=read(a.fields)["field_offset_candidates"]
    module,=read(a.mapping)["candidates"]
    result=metadata_layout(nso,raw,meta,registration)
    calls=getter_callers(nso,all_method_names(raw,meta),module)
    result["getter_callers"]=calls
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!="getter_callers"}|
          dict(getter_first_hop=len(calls["first_hop"]),getter_second_hop=len(calls["second_hop"]),
               getter_first_hop_owners=[r["owner_candidate"] for r in calls["first_hop"]]),sort_keys=True),flush=True)

if __name__=="__main__":main()
