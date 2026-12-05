"""Bounded original Marshal method and caller inventory; no disk offset inference."""
import argparse
import json
from pathlib import Path
import re
from bdsp_roaming_save_identity import cross_image_entries, inspect
from bdsp_roaming_save_provenance import direct_refs, owner_of
from bdsp_roaming_hash_index_audit import require

HASH_ROOT=47103984
SIZE_ROOT=36466256
NS="System.Runtime.InteropServices"
NAMES=re.compile(r"SizeOf|OffsetOf|StructureToPtr|PtrToStructure|DestroyStructure|Marshal|Unmarshal",re.I)
SAVE=re.compile(r"Save|Load|Serializ|Deserializ|Pack|Unpack|Read|Write|Binary|Enc_SV_Data",re.I)

def marshal_alias(a):
    return a["owner"]=="Marshal" and a["namespace"]==NS and bool(NAMES.search(a["name"]))

def save_alias(a):
    return bool(SAVE.search(a["owner"]) or (a["owner"]=="PlayerWork" and SAVE.search(a["name"])))

def anchored_call(row,site,target,owner,name,namespace):
    matches=[c for c in row["calls"] if c["site"]==site and c["target"]==target and c["operation"]=="bl"]
    if len(matches)!=1 or not any(a["owner"]==owner and a["name"]==name and a["namespace"]==namespace for a in matches[0]["aliases"]):
        raise ValueError("native call identity drift")
    return matches[0]

def anchors(row,initializer,layout):
    if row["root"]!=HASH_ROOT or not any(a["owner"]=="PlayerWork" and a["name"]=="makeSaveDataHash" for a in row["aliases"]):
        raise ValueError("hash owner drift")
    identity=initializer["identities"]["marshal_type_handle"]
    if (identity["definition_index"],identity["tag"])!=(4180,2):
        raise ValueError("marshal type handle drift")
    encounter,=[f for f in initializer["fields"] if f["name"]=="enc_sv_data"]
    if (encounter["type_definition"],encounter["offset_candidate"],encounter["type_size_words"])!=(5231,600,[96,392,0,0]):
        raise ValueError("encounter registration drift")
    if layout["record"]["definition_index"]!=5228 or layout["record"]["size_words"][:2]!=[48,32]:
        raise ValueError("record registration drift")
    calls=[anchored_call(row,47104148,45192400,"Type","GetTypeFromHandle","System"),
           anchored_call(row,47104196,SIZE_ROOT,"Marshal","SizeOf",NS)]
    require(row,{47104160:("mov","x22, x0"),47104188:("mov","x0, x22"),
                 47104192:("mov","x1, xzr"),47104200:("mov","w3, w0")})
    return dict(type_handle=identity,call_anchors=calls,managed_encounter_offset=600,
                registered_encounter_size=392,registered_record_size=32)

def inventory(nso,entries):
    candidates={pc:[a for a in aliases if marshal_alias(a)] for pc,aliases in entries.items()}
    candidates={pc:aliases for pc,aliases in candidates.items() if aliases}
    if SIZE_ROOT not in candidates or len(candidates)>256:
        raise ValueError("marshal inventory coverage")
    seg=nso.segments[0]; starts=sorted(entries)
    refs=list(direct_refs(seg["data"],seg["rva"],set(candidates)))
    for r in refs:
        owner=owner_of(r["site"],starts,entries)
        r["owner_candidate"]=owner
        r["save_related_name_candidate"]=bool(owner and any(save_alias(a) for a in owner["aliases"]))
    selected={r["owner_candidate"]["entry"] for r in refs if r["save_related_name_candidate"]}
    if len(selected)>256:raise ValueError("save-related caller budget")
    windows=inspect(nso,entries,set(candidates)|selected,limit=8192)
    return dict(marshal_methods=[dict(rva=pc,aliases=aa) for pc,aa in sorted(candidates.items())],
                direct_references=refs,save_related_windows=[w for w in windows if w["root"] in selected],
                marshal_windows=[w for w in windows if w["root"] in candidates],
                indirect_calls_resolved=False,function_boundaries_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("initializer","layout","modules","output"):p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    entries,modules,skipped=cross_image_entries(nso,raw,meta,read(a.modules))
    if skipped or len(modules)!=45:raise ValueError("cross-image coverage")
    row,=inspect(nso,entries,[HASH_ROOT])
    anchor=anchors(row,read(a.initializer),read(a.layout))
    inv=inventory(nso,entries)
    result=dict(schema="BDSP.RoamingMarshalInventory.V1",anchors=anchor,inventory=inv,
                native_disk_offsets_verified=False,actual_save_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(anchors=anchor,marshal_methods=inv["marshal_methods"],
          direct_reference_count=len(inv["direct_references"]),
          save_related_callers=[dict(root=w["root"],aliases=w["aliases"],calls=w["calls"]) for w in inv["save_related_windows"]],
          native_disk_offsets_verified=False),sort_keys=True),flush=True)

if __name__=="__main__":main()
