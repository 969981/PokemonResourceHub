"""Resolve native SaveSystem I/O aliases and bounded EncountResult index provenance.
Local witnesses are not full function-entry reachability or disk-offset proof.
"""
import argparse
import json
from pathlib import Path
from collections import Counter
from bdsp_roaming_save_identity import cross_image_entries,inspect
from bdsp_roaming_save_provenance import direct_refs,owner_of
from bdsp_versioned_save_reference import SOURCES,reaching_defs,canon

WRAPPERS={36465296:2365792,36465664:2364736,36466256:2365184,36466272:2365504}
SAVE=31323104
LOAD=31324592
FIELD_TYPE="EncountResult"

def verify_wrappers(graph):
    windows={w["root"]:w for w in graph["windows"]}
    for root,target in WRAPPERS.items():
        if not any(e.get("target")==target and e["operation"]=="b" for e in windows[root]["edges"]):
            raise ValueError("wrapper tail drift")
    return windows

def resolve_edges(edges,entries):
    return [e|{"target_aliases":entries.get(e.get("target"),[])} for e in edges]

def local_candidates(ins,load,store):
    """Collect every local X20 definition reaching the load from itself.
    This overapproximates entry feasibility, not proof of a unique producer.
    """
    result=[]
    for i in ins:
        if i.address>=load:break
        _,writes=i.regs_access()
        if "x20" not in {canon(i.reg_name(r)) for r in writes}:continue
        defs=reaching_defs(ins,i.address,"x20").get(load,frozenset())
        if i.address in defs:
            result.append(dict(site=i.address,operation=i.mnemonic,operands=i.op_str,
                               unique_from_candidate=defs==frozenset({i.address})))
    local=reaching_defs(ins,load,"x22").get(store,frozenset())
    return dict(x20_candidates=result,index_load_unique_from_local_entry=local==frozenset({load}),
                entry_reachability_verified=False)

def audit(nso,entries,graph,layout):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    windows=verify_wrappers(graph)
    owners={pc for pc,aa in entries.items() if any(a["owner"]==FIELD_TYPE and a["namespace"]=="Dpr.Field" for a in aa)}
    if not owners or len(owners)>128:raise ValueError("EncountResult method coverage")
    fields=[f for f in layout["candidate_fields"] if f["owner"]==FIELD_TYPE and f["namespace"]=="Dpr.Field" and f["field"]=="MP_SaveIndex" and f["kind"]==8]
    if len(fields)!=1:raise ValueError("MP_SaveIndex metadata drift")
    roots={r for r,_,_ in SOURCES}
    rows={w["root"]:w for w in inspect(nso,entries,owners|roots,limit=8192)}
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    evidence=[]
    for root,load,store in SOURCES:
        row=rows[root];ins=list(md.disasm(nso.read(root,row["window_bytes"]),root))
        ops={i.address:(i.mnemonic,i.op_str) for i in ins}
        if ops.get(load)!=("ldr","w22, [x20, #0x48]") or ops.get(store)!=("str","w22, [x8, #0x84]"):
            raise ValueError("index anchor drift")
        evidence.append(dict(root=root,load=load,store=store,**local_candidates(ins,load,store),
                             calls=row["calls"],indirect=row["indirect"]))
    field_windows=[]
    for pc in sorted(owners):
        w=rows[pc]
        accesses=[i for i in w["instructions"] if "#0x48]" in i["operands"] and i["operation"].startswith(("ldr","str","ldur","stur"))]
        field_windows.append(dict(root=pc,aliases=w["aliases"],sha256=w["sha256"],accesses=accesses,calls=w["calls"]))
    seg=nso.segments[0];starts=sorted(entries)
    targets=set(WRAPPERS.values())|owners
    refs=list(direct_refs(seg["data"],seg["rva"],targets))
    for r in refs:r["owner_candidate"]=owner_of(r["site"],starts,entries)
    io={str(pc):resolve_edges(windows[pc]["edges"],entries) for pc in (SAVE,LOAD)}
    return dict(schema="BDSP.RoamingNativeProvenance.V1",wrapper_tails=WRAPPERS,
                save_io_edges=io,wrapper_and_object_refs=refs,
                reference_counts=dict(Counter(str(r["target"]) for r in refs)),
                index_field=fields[0],field_windows=field_windows,index_sources=evidence,
                full_object_provenance_verified=False,native_disk_offsets_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("graph","crosswalk","modules","output"):p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");nso=NSO(load(None));nso.dynamic()
    entries,modules,skipped=cross_image_entries(nso,raw,bind(raw),read(a.modules))
    if skipped or len(modules)!=45:raise ValueError("module coverage")
    result=audit(nso,entries,read(a.graph),read(a.crosswalk))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(save_io_edges=result["save_io_edges"],reference_counts=result["reference_counts"],
          index_field=result["index_field"],field_windows=result["field_windows"],
          index_sources=result["index_sources"],native_disk_offsets_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":main()
