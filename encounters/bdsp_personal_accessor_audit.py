"""BDSP PersonalData accessor and explicit row-index evidence, not runtime lookup proof."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

from bdsp_personal_native_inventory import PML,read_asset,object_name
from bdsp_unity_locator import unpack
from bdsp_underground_native import serialized,object_reader
from bdsp_gamesettings_native import decode_object
from bdsp_native_roaming_personal_replay import SOURCE_BLOB,GETTERS
from bdsp_native_traits_replay import audit_helpers
from bdsp_native_rng_replay import OBJ,execute
from bdsp_metadata_images import bind

PARAM=38408176
FIELDS={20:"sex",22:"initial_friendship",26:"tokusei1",27:"tokusei2",28:"tokusei3",30:"form_max"}
SOURCE=dict(path=PML+"/personal_masterdatas",git_blob=SOURCE_BLOB,bytes=125957)

def read_rows(root):
    raw=read_asset(SOURCE,root);header,payload=unpack(raw);objects_found={}
    for node in header["nodes"]:
        if node["flags"]!=4:continue
        sf=payload[node["offset"]:node["offset"]+node["size"]]
        _,types,objects=serialized(sf)
        for pid,obj in objects.items():
            t=types[obj["type_index"]]
            if t["class_id"]!=114:continue
            reader=object_reader(sf,obj);name=object_name(reader)
            if name not in ("PersonalTable","AddPersonalTable"):continue
            if name in objects_found:raise ValueError("ambiguous PersonalData object")
            data=decode_object(object_reader(sf,obj),t["tree"])
            key="Personal" if name=="PersonalTable" else "AddPersonal"
            objects_found[name]=(data[key],dict(path_id=pid,sha256=hashlib.sha256(reader.data).hexdigest()))
    if set(objects_found)!={"PersonalTable","AddPersonalTable"}:raise ValueError("missing PersonalData objects")
    return objects_found

def index_evidence(rows,add):
    if len(rows)!=560 or len(add)!=651:raise ValueError("pinned table count")
    identities=[];by_species={}
    for ordinal,r in enumerate(rows):
        entry=dict(ordinal=ordinal,id=r["id"],monsno=r["monsno"],form_index=r["form_index"],
            form_max=r["form_max"],valid_flag=r["valid_flag"])
        if any(type(v) is not int for k,v in entry.items() if k!="valid_flag") or type(entry["valid_flag"]) not in (int,bool):raise ValueError("noninteger row identity")
        identities.append(entry);by_species.setdefault(r["monsno"],[]).append(ordinal)
    additional=[dict(ordinal=i,monsno=r["monsno"],formno=r["formno"],valid_flag=r["valid_flag"]) for i,r in enumerate(add)]
    return dict(rows=identities,additional=additional,unique_species=len(by_species),
        id_equals_ordinal=sum(r["id"]==r["ordinal"] for r in identities),
        species_equals_ordinal=sum(r["monsno"]==r["ordinal"] for r in identities),
        duplicated_species={str(k):v for k,v in by_species.items() if len(v)>1},
        duplicate_explicit_add_keys=[list(k) for k,n in Counter((r["monsno"],r["formno"]) for r in additional).items() if n>1],
        runtime_data_id_verified=False)

def layouts(nso,raw,prior):
    from bdsp_roaming_generator_audit import field_inventory
    to,ts=struct.unpack_from("<II",raw,160)
    meta=bind(raw)
    if ts!=meta["type_count"]*92:raise ValueError("type table stride")
    # GetPersonalData returns type index 16410; GetParam takes the same type.
    # Byval index identifies the managed data type, not the serialized class.
    indices={i for i in range(meta["type_count"]) if struct.unpack_from("<i",raw,to+92*i+8)[0]==16410}
    if not indices:raise ValueError("GetParam data type identity missing")
    types=field_inventory(raw,meta,type_indices=indices)
    registration,=prior["field_offset_candidates"]
    if registration["anchor_matches"]!=6:raise ValueError("registration anchors")
    result=[]
    for t in types:
        row=nso.ptr(registration["field_offset_table"]+8*t["type_index"])
        size_row=nso.ptr(registration["type_size_table"]+8*t["type_index"])
        offsets=struct.unpack("<"+"i"*len(t["fields"]),nso.read(row,4*len(t["fields"])))
        size=struct.unpack("<I",nso.read(size_row,4))[0]
        result.append(t|dict(instance_size_candidate=size,field_row=row,
            fields=[f|dict(offset_candidate=o) for f,o in zip(t["fields"],offsets)]))
    return result

def readonly_pages(nso,code,rva):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    from capstone.arm64 import ARM64_OP_IMM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    ro=nso.segments[1];out={}
    for i in md.disasm(code,rva):
        if i.mnemonic not in ("adr","adrp") or i.operands[-1].type!=ARM64_OP_IMM:continue
        page=i.operands[-1].imm&~4095
        if ro["rva"]<=page and page+4096<=ro["rva"]+ro["size"]:
            out[page]=nso.read(page,4096)
    return out

def classify_reads(samples,layout):
    if len(samples)!=2 or any(r["status"]!="returned" for r in samples):return []
    offsets={f["offset_candidate"]:f["name"] for f in layout["fields"] if f["offset_candidate"]>=16}
    common=set((r["offset"],r["width"],r["site"]) for r in samples[0]["reads"])
    common &= set((r["offset"],r["width"],r["site"]) for r in samples[1]["reads"])
    result=[]
    for offset,width,site in sorted(common):
        if offset not in offsets or width not in (1,2,4):continue
        for signed in (False,True):
            if all((int.from_bytes(bytes.fromhex(r["pattern"])[offset:offset+width],"little",signed=signed)&0xffffffff)==r["actual"] for r in samples):
                result.append(dict(field=offsets[offset],offset=offset,width=width,site=site,signed=signed))
    return result

def probe(nso,windows,layout):
    code=windows[PARAM];extra=readonly_pages(nso,code,PARAM);rows=[]
    size=layout["instance_size_candidate"]
    if not 16<size<=4096:raise ValueError("unsupported personal object size")
    for param in range(110):
        samples=[]
        for salt in (17,143):
            obj=bytes((i*37+salt)&255 for i in range(size))
            r,_=execute(windows,PARAM,obj,(OBJ,param,0),extra_data=extra,capture_object_reads=True)
            samples.append(dict(status=r["status"],actual=r["return_u32"],last_rva=r["last_rva"],
                reads=r["object_reads"],pattern=obj.hex()))
        candidates=classify_reads(samples,layout)
        rows.append(dict(param=param,samples=[{k:v for k,v in r.items() if k!="pattern"} for r in samples],
            field_candidates=candidates,unique_field=len({r["field"] for r in candidates})==1))
    return rows

def data_id_reference(species,form,valid,form_index,form_count):
    if not 1<=species<=493:return 0
    if not form or not valid or not form_index or form>=form_count:return species
    return form_index+form-1

def full_form_index_evidence(rows):
    """Apply the recovered formula to actual decoded rows; audit all identities.
    This is a static data/model comparison, separate from native replay.
    """
    if len(rows)!=560:raise ValueError("personal row count")
    results=[];unresolved=[]
    for species in range(1,494):
        base=rows[species]
        if base["monsno"]!=species:
            unresolved.append(dict(species=species,reason="base ordinal species mismatch"))
            continue
        valid,index,count=base["valid_flag"],base["form_index"],base["form_max"]
        if not 0<=count<=255 or not 0<=index<=65535:
            raise ValueError("unexpected native form fields")
        for form in range(max(1,count)):
            result=data_id_reference(species,form,valid,index,count)
            target=rows[result] if 0<=result<len(rows) else None
            results.append(dict(species=species,form=form,data_id_candidate=result,
                target_id=target["id"] if target else None,
                target_species=target["monsno"] if target else None,
                explicit_species_match=target is not None and target["monsno"]==species,
                id_ordinal_match=target is not None and target["id"]==result))
    reached={r["data_id_candidate"] for r in results if r["explicit_species_match"]}
    return dict(rows=results,unresolved=unresolved,query_count=len(results),
        species_matches=sum(r["explicit_species_match"] for r in results),
        covered_ordinals=sorted(reached),uncovered_ordinals=sorted(set(range(len(rows)))-reached),
        native_runtime_lookup_verified=False)

def data_id_replay(windows):
    # Begin after class initialization. All pointers and record bytes below
    # are synthetic live-ins; no actual game save or runtime is accessed.
    start=38407848
    stops=(38407976,38407996,38408028)
    entry=38407760
    if hashlib.sha256(windows[entry]).hexdigest()!="e4a5f7cbff8e715ba70dae5a26bb9369368d70fb73c9be40e7e250217655c33a":
        raise ValueError("GetDataID window drift")
    array=0x200000000
    rows=[]
    for species in (0,1,25,481,488,493,494,65535):
        for form in (0,1,2,3,255,65535):
            for valid,index,count in ((0,500,3),(1,0,3),(1,500,1),(1,500,3)):
                obj=bytearray(1024)
                struct.pack_into("<Q",obj,0,OBJ+0x40)
                struct.pack_into("<Q",obj,0x40+0xb8,OBJ+0x200)
                struct.pack_into("<Q",obj,0x200,OBJ+0x220)
                struct.pack_into("<Q",obj,0x220+0x18,array)
                struct.pack_into("<B",obj,0x310,valid)
                struct.pack_into("<H",obj,0x316,index)
                struct.pack_into("<B",obj,0x318,count)
                arr=bytearray(0x20+494*8)
                struct.pack_into("<I",arr,0x18,494)
                if species<494:struct.pack_into("<Q",arr,0x20+species*8,OBJ+0x300)
                result,_=execute(windows,start,bytes(obj),(0,0,0),
                    extra_registers={"x19":species,"x20":form,"x21":OBJ},
                    stop_before=stops,extra_data={array:bytes(arr)})
                expected=data_id_reference(species,form,valid,index,count)
                rows.append(dict(species=species,form=form,valid=valid,index=index,count=count,
                    expected=expected,actual=result["return_u32"],status=result["status"],
                    matched=result["status"]=="reached_boundary" and result["return_u32"]==expected))
    return dict(samples=rows,matches=sum(r["matched"] for r in rows),expected=len(rows),
        synthetic_live_ins=True,runtime_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mapping",type=Path,required=True);p.add_argument("--fields",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path);g.add_argument("--public-pinned",action="store_true")
    a=p.parse_args();root=a.source.resolve() if a.source else None
    nso=NSO(load(root));nso.dynamic();raw,_=fetch("metadata",root)
    windows,getters=audit_helpers(nso,raw,json.loads(a.mapping.read_text(encoding="utf-8")),GETTERS)
    from bdsp_personal_param_dispatch import audit as audit_dispatch
    dispatch_report=audit_dispatch(nso,windows,getters)
    layout=layouts(nso,raw,json.loads(a.fields.read_text(encoding="utf-8")))
    from bdsp_personal_param_reference import verify_dispatch
    if len(layout)!=1:raise ValueError("ambiguous SheetPersonal layout")
    logical_reference=verify_dispatch(dispatch_report,layout[0])
    tables=read_rows(root);rows,p=tables["PersonalTable"];add,q=tables["AddPersonalTable"]
    index=index_evidence(rows,add)
    probes=[dict(type_name=l["type_name"],type_index=l["type_index"],rows=probe(nso,windows,l)) for l in layout]
    result=dict(source=SOURCE,personal_object=p,additional_object=q,index=index,layouts=layout,
        getters=getters,probes=probes,dispatch=dispatch_report,logical_reference=logical_reference,full_form_index=full_form_index_evidence(rows),expected_fields=FIELDS,data_id_replay=data_id_replay(windows),
        runtime_lookup_verified=False,parameter_mapping_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps(dict(row_count=len(index["rows"]),additional_count=len(index["additional"]),
        dispatch_classified=dispatch_report["classified"],dispatch_verified=dispatch_report["verified"],
        dispatch_unique_targets=dispatch_report["unique_targets"],
        form_query_count=result["full_form_index"]["query_count"],form_species_matches=result["full_form_index"]["species_matches"],
        form_covered_ordinals=len(result["full_form_index"]["covered_ordinals"]),
        data_id_matches=result["data_id_replay"]["matches"],data_id_expected=result["data_id_replay"]["expected"],
        unique_species=index["unique_species"],id_equals_ordinal=index["id_equals_ordinal"],
        species_equals_ordinal=index["species_equals_ordinal"],layout_count=len(layout),
        parameter_candidates=[dict(type_name=x["type_name"],rows=[r for r in x["rows"] if r["param"] in FIELDS]) for x in probes]),sort_keys=True),flush=True)
    if dispatch_report["verified"]!=dispatch_report["classified"] or not dispatch_report["classified"]:
        raise ValueError("GetParam leaf differential mismatch")
    if not layout:raise ValueError("personal metadata layout unavailable")
    if result["data_id_replay"]["matches"]!=192:raise ValueError("GetDataID arithmetic differential mismatch")
if __name__=="__main__":main()
