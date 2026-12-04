"""Find candidate IL2CPP interop registrations for original save structures.

Seven-pointer layout is a structural hypothesis, not a verified runtime
Il2CppInteropData ABI. No disk offset is inferred from registered sizes.
"""
import argparse
import json
from pathlib import Path
import struct
from collections import defaultdict
from bdsp_roaming_save_identity import names_at
from bdsp_roaming_marshal_graph import raw_window
from bdsp_roaming_save_identity import cross_image_entries

TARGETS={4180:"SaveData",5231:"ENC_SV_DATA",5228:"MV_POKE_DATA"}
SLOTS=("delegate_wrapper","marshal_to_native","marshal_from_native",
       "marshal_cleanup","create_ccw","guid","type")

def registered_types(nso,raw,meta,reg):
    name=names_at(raw);to,_=struct.unpack_from("<II",raw,160)
    table=reg["preceding_pairs"][-2]["pointer"];count=reg["preceding_pairs"][-2]["count"]
    if not 0<count<=200000:raise ValueError("type table budget")
    for i,n in TARGETS.items():
        if i>=meta["type_count"] or name(struct.unpack_from("<I",raw,to+92*i)[0])!=n:
            raise ValueError("target type identity drift")
    ptrs=set();targets=defaultdict(list)
    for i in range(count):
        ptr=nso.ptr(table+8*i)
        if not ptr:continue
        ptrs.add(ptr)
        data,bits=struct.unpack("<QI",nso.read(ptr,12))
        if (bits>>16)&255 in (0x11,0x12) and data in TARGETS:
            targets[ptr].append(dict(type_index=i,definition_index=data,name=TARGETS[data],kind=(bits>>16)&255))
    if {t["definition_index"] for ts in targets.values() for t in ts}!=set(TARGETS):
        raise ValueError("target type pointer coverage")
    return ptrs,targets

def interop_row(nso,address,types):
    """Return a candidate only for five code pointers, data GUID and type."""
    try:
        values=[nso.ptr(address+8*i) for i in range(7)]
        if values[-1] not in types:return None
        if any(v and not nso.in_text(v) for v in values[:5]):return None
        if not any(values[:5]):return None
        if values[5]:
            if nso.in_text(values[5]):return None
            nso.read(values[5],16)
        return dict(address=address,**dict(zip(SLOTS,values)))
    except (ValueError,struct.error):return None

def scan_tables(nso,module_array,types,targets):
    anchors=sorted(dst for dst,add in nso.reloc.items() if add==module_array)
    candidates=[]
    for anchor in anchors:
        # Count-pointer pairs preceding a known module array pointer.
        # Distances are deliberately enumerated rather than assumed.
        for delta in range(16,145,16):
            pair=anchor-delta
            try:
                count=nso.u64(pair-8);table=nso.ptr(pair)
                if not 0<count<=20000 or table%8:continue
                nso.read(table,count*56)
            except (ValueError,struct.error):continue
            rows=[]
            for j in range(count):
                r=interop_row(nso,table+j*56,types)
                if r is None:break
                rows.append(r)
            if len(rows)!=count:continue
            selected=[r|dict(type_aliases=targets[r["type"]]) for r in rows if r["type"] in targets]
            candidates.append(dict(module_array_reference=anchor,count_pointer=pair-8,
                 table_pointer=pair,table=table,count=count,selected=selected,
                 unique_type_count=len({r["type"] for r in rows})))
    return anchors,candidates

def targeted_rows(nso,types,targets):
    rows=[]
    for dst,add in nso.reloc.items():
        if add not in targets:continue
        r=interop_row(nso,dst-48,types)
        if r is None:continue
        neighbors=[interop_row(nso,r["address"]+56*k,types) is not None for k in (-2,-1,1,2)]
        rows.append(r|dict(type_aliases=targets[add],neighbor_shape_matches=neighbors))
    return rows

def audit(nso,raw,meta,reg,modules):
    types,targets=registered_types(nso,raw,meta,reg)
    a,=[a for a in modules["module_array_candidates"] if a["count"]==45 and "Assembly-CSharp.dll" in a["names"]]
    anchors,tables=scan_tables(nso,a["start"],types,targets)
    hits=targeted_rows(nso,types,targets)
    entries,images,skipped=cross_image_entries(nso,raw,meta,modules)
    if skipped or len(images)!=45:raise ValueError("module coverage")
    functions={r[k] for r in hits for k in SLOTS[1:4] if r[k]}
    functions|={r[k] for t in tables for r in t["selected"] for k in SLOTS[1:4] if r[k]}
    if len(functions)>128:raise ValueError("target helper budget")
    starts=sorted(entries)
    windows=[raw_window(nso,entries,starts,pc,limit=256) for pc in sorted(functions)]
    return dict(schema="BDSP.SaveInteropRegistration.V1",type_pointer_candidates=targets,
        module_array_references=anchors,table_candidates=tables,
        target_row_candidates=hits,helper_windows=windows,
        runtime_registration_verified=False,native_disk_offsets_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("fields","modules","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    reg,=read(a.fields)["field_offset_candidates"]
    result=audit(nso,raw,meta,reg,read(a.modules))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
