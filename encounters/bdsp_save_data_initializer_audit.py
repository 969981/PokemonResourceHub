"""Inspect SaveData class initializer and registered layout with pinned native evidence.

Version values are not inferred from nearby constants. The initializer output
and actual Marshal.SizeOf remain distinct from static registration sizes.
"""
import argparse
import json
from pathlib import Path
import struct
from bdsp_roaming_save_identity import cross_image_entries,inspect,names_at
from bdsp_roaming_global_slot_xref import page_refs

CCTOR=28481040
PUBLISH=28481148
SAVE=4180
PLAYER=4178

def usage_identity(report,key,definition,tag):
    slot=report["usage"]["slots"][key]
    candidates={(r.get("definition_index"),r.get("tag"),r.get("type_index"),r.get("usage_index"))
                for r in slot.get("candidates",[])}
    if len(candidates)!=1:raise ValueError("ambiguous usage identity")
    row,=candidates
    if row[:2]!=(definition,tag):raise ValueError("usage identity drift")
    return dict(definition_index=row[0],tag=row[1],type_index=row[2],usage_index=row[3],slot=slot["slot"],cell=slot["cell"])

def describe_fields(nso,raw,reg,layout,meta):
    from bdsp_roaming_record_layout import type_entry
    table=reg["preceding_pairs"][-2]["pointer"]
    count=reg["preceding_pairs"][-2]["count"]
    name=names_at(raw);to,_=struct.unpack_from("<II",raw,160)
    out=[]
    for f in layout["fields"]:
        index=f["type_index"]
        if not 0<=index<count:raise ValueError("field type index")
        ptr=nso.ptr(table+index*8)
        data,bits=struct.unpack("<QI",nso.read(ptr,12))
        row=f|dict(kind=(bits>>16)&255,attributes=bits&0xffff,is_static=bool(bits&0x10))
        try:
            t=type_entry(nso,ptr,meta["type_count"])
            definition=t.get("definition_index",t.get("element",{}).get("definition_index"))
            if definition is not None:
                n,ns=map(name,struct.unpack_from("<II",raw,to+definition*92))
                sz=nso.ptr(reg["type_size_table"]+definition*8)
                row.update(type_definition=definition,type_name=n,type_namespace=ns,
                    type_size_words=list(struct.unpack("<IIII",nso.read(sz,16))) if sz else [])
            row["registered_type"]=t
        except (ValueError,struct.error) as exc:row["type_resolution_error"]=str(exc)
        out.append(row)
    return out

def initializer(nso,entries):
    rows=inspect(nso,entries,[CCTOR])
    row,=rows
    if not any(a["owner"]=="SaveData" and a["name"]==".cctor" for a in row["aliases"]):
        raise ValueError("initializer identity")
    ops={i["site"]:(i["operation"],i["operands"]) for i in row["instructions"]}
    if ops.get(PUBLISH)!=("str","x19, [x0]"):raise ValueError("publish anchor")
    # Retain all immediate definitions, calls and stores; never equate constants
    # in unrelated registers with an initialized array value.
    row["immediates"]=[i for i in row["instructions"] if i["operation"] in ("mov","movz","movk","movn") and "#" in i["operands"]]
    row["stores"]=[i for i in row["instructions"] if i["operation"].startswith(("str","stp","stur"))]
    return row

def owner_windows(nso,entries,slot_report):
    # Prior bounded basic-block pass misses accesses across initialization
    # branches. Inspect relevant owners, including cctors and battle handlers.
    selected={CCTOR,47141728,47141936,47142048,46383280,26952960}
    relevant=[]
    for r in slot_report["references"]:
        owner=r.get("owner_candidate")
        if r["slot"]!=0x4b79518 or not owner:continue
        if any(a["owner"] in ("PlayerWork","EncountDataWork","FieldEncount","FieldManager","BattleManager","EncountTools") and
            any(s in a["name"].lower() for s in ("move","encount","battle","init","reset","cctor","clear"))
            for a in owner["aliases"]):
            selected.add(owner["entry"])
    if len(selected)>256:raise ValueError("focused owner budget")
    for row in inspect(nso,entries,selected):
        accesses=[]
        for i in row["field84_accesses"]:
            pc=i["site"]
            prev=[v for v in row["instructions"] if pc-48<=v["site"]<=pc]
            if any(v["operation"]=="ldr" and "#0xb8]" in v["operands"] for v in prev):
                accesses.append(dict(access=i,preceding=prev))
        if accesses:relevant.append(dict(root=row["root"],aliases=row["aliases"],accesses=accesses))
    return dict(selected_count=len(selected),candidates=relevant,complete_dataflow_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("version","xref","fields","modules","output"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    reg,=read(a.fields)["field_offset_candidates"]
    report=read(a.version)
    if not report["usage"]["known_anchor_verified"]:raise ValueError("known usage anchor")
    identities={key:usage_identity(report,key,definition,tag) for key,definition,tag in
        (("known_playerwork",PLAYER,1),("version_table_class",SAVE,1),("marshal_type_handle",SAVE,2))}
    layout,=[t for t in report["type_candidates"] if t["definition_index"]==SAVE]
    if layout["size_words"]!=[1992,979108,8,0] or len(layout["fields"])!=83:raise ValueError("SaveData size drift")
    fields=describe_fields(nso,raw,reg,layout,meta)
    entries,modules,skipped=cross_image_entries(nso,raw,meta,read(a.modules))
    if skipped or len(modules)!=45:raise ValueError("cross-image coverage")
    init=initializer(nso,entries)
    owners=owner_windows(nso,entries,read(a.xref))
    result=dict(schema="BDSP.SaveDataInitializerAudit.V1",identities=identities,
        registered_sizes=layout["size_words"],fields=fields,initializer=init,inline_candidates=owners,
        real_version_lengths_verified=False,marshal_runtime_size_verified=False,disk_layout_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(identities=identities,registered_sizes=layout["size_words"],
        field_count=len(fields),static_fields=[f for f in fields if f["is_static"]],
        encounter_fields=[f for f in fields if "enc" in f["name"].lower()],
        initializer=init,inline_candidates=owners,real_version_lengths_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":main()
