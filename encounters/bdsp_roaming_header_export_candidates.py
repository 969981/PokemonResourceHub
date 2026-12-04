"""Bounded native individual byte-export candidate audit; no export execution."""
import argparse
import json
from pathlib import Path
import re
from bdsp_roaming_save_identity import cross_image_entries,inspect
from bdsp_roaming_signature_audit import signature
from bdsp_save_payload_callers import describe_type,byte_array

NS="Pml.PokePara"
OWNERS={"CoreDataHeader","CoreData","CoreParam","PokemonParam","Accessor","Encoder"}
NAME=re.compile(r"serial|deserial|byte|buffer|export|import|pack|unpack|copy|data|encode|decode",re.I)

def byte_carrier(t):
    # Byref arrays are candidates as well, not AAPCS scalar arguments.
    if t.get("kind")==0x1d and t.get("element_kind")==5:
        return "byref_byte_array" if t.get("byref") else "byte_array"
    if t.get("kind")==0x0f:return "pointer_element_unresolved"
    if t.get("kind") in (0x18,0x19):return "native_integer_candidate"
    return None

def select_signature(s):
    out=[]
    r=byte_carrier(s["return_type"])
    if r:out.append(dict(role="return",carrier=r))
    for p in s["parameters"]:
        carrier=byte_carrier(p["type"])
        if carrier:out.append(dict(role="parameter",ordinal=p["ordinal"],name=p["name"],carrier=carrier))
    return out

def anchors(window):
    """Identify byte-copy-like operations, not ownership or exact file offsets."""
    out=[]
    for i in window["instructions"]:
        op,args=i["operation"],i["operands"]
        if op in ("ldr","ldur","ldp","str","stur","stp","ldrb","strb","ldrh","strh") and re.search(r"\[x\d+(?:, #(?:0x20|0x18|8|4))?\]",args):
            out.append(i)
    return out

def audit(nso,raw,meta,reg,modules,header):
    if header["schema"]!="BDSP.RoamingHeaderIdentity.V1" or not header["native_accessor_storage_supported"]:
        raise ValueError("header evidence missing")
    entries,images,skipped=cross_image_entries(nso,raw,meta,modules)
    if skipped or len(images)!=45:raise ValueError("module coverage")
    candidates={}
    for pc,aliases in entries.items():
        for a in aliases:
            if a["namespace"]!=NS or a["owner"] not in OWNERS:continue
            s=signature(raw,a)
            s["return_type"]=describe_type(nso,raw,meta,reg,s["return_type_index"])
            for p in s["parameters"]:p["type"]=describe_type(nso,raw,meta,reg,p["type_index"])
            carriers=select_signature(s)
            if carriers or NAME.search(a["name"]):
                candidates.setdefault(pc,[]).append(dict(signature=s,carriers=carriers,
                    name_candidate=bool(NAME.search(a["name"]))))
    if not candidates or len(candidates)>512:raise ValueError("candidate budget")
    windows=inspect(nso,entries,candidates,limit=2048)
    selected=[]
    for w in windows:
        hits=candidates[w["root"]]
        selected.append(dict(root=w["root"],aliases=w["aliases"],signatures=hits,
            window_bytes=w["window_bytes"],sha256=w["sha256"],instructions=w["instructions"],
            copy_like_accesses=anchors(w),calls=w["calls"],indirect=w["indirect"]))
    direct_byte_roots={r["root"] for r in selected if any(
        c["carrier"] in ("byte_array","byref_byte_array")
        for s in r["signatures"] for c in s["carriers"])}
    children={c["target"] for w in selected if w["root"] in direct_byte_roots
        for c in w["calls"] if c["aliases"] and c["target"] not in candidates}
    if len(children)>256:raise ValueError("export child budget")
    child_windows=inspect(nso,entries,children,limit=1024) if children else []
    return dict(schema="BDSP.RoamingHeaderExportCandidates.V1",candidate_count=len(selected),
        direct_byte_roots=sorted(direct_byte_roots),candidates=selected,child_windows=child_windows,
        byte_carrier_candidates_only=True,original_export_layout_verified=False,
        stored_seed_to_pkhex_ec_verified=False,actual_save_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("fields","modules","header","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");nso=NSO(load(None));nso.dynamic()
    reg,=read(a.fields)["field_offset_candidates"]
    result=audit(nso,raw,bind(raw),reg,read(a.modules),read(a.header))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(schema=result["schema"],candidate_count=result["candidate_count"],
        direct_byte_roots=result["direct_byte_roots"],
        candidates=[dict(root=w["root"],signatures=w["signatures"],sha256=w["sha256"],
            calls=w["calls"],copy_like_accesses=w["copy_like_accesses"][:24],
            instructions=w["instructions"] if w["root"] in result["direct_byte_roots"] else []) for w in result["candidates"]],
        child_windows=[dict(root=w["root"],aliases=w["aliases"],calls=w["calls"]) for w in result["child_windows"]],
        original_export_layout_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":main()
