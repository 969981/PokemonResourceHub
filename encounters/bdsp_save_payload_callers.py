"""Original SaveSystem byte-array argument signature and caller evidence.
Only bounded static callsite dataflow; no real save access or writes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
from collections import Counter
from bdsp_roaming_save_identity import cross_image_entries,inspect,names_at
from bdsp_roaming_save_provenance import direct_refs,owner_of
from bdsp_versioned_save_reference import reaching_defs,canon

TARGETS={31323104:"Save",31323776:"SaveAsync",31324592:"LoadCore",
         31322992:"GetLoadedData",47103984:"makeSaveDataHash",47102464:"VerifySaveData"}

def describe_type(nso,raw,meta,reg,index):
    table=reg["preceding_pairs"][-2]["pointer"];count=reg["preceding_pairs"][-2]["count"]
    if not 0<=index<count:raise ValueError("signature type index")
    ptr=nso.ptr(table+8*index)
    data,bits=struct.unpack("<QI",nso.read(ptr,12))
    kind=(bits>>16)&255
    result=dict(type_index=index,kind=kind,entry_rva=ptr,byref=bool(bits&(1<<30)))
    if kind in (0x11,0x12) and data<meta["type_count"]:
        to,_=struct.unpack_from("<II",raw,160)
        name=names_at(raw);n,ns=map(name,struct.unpack_from("<II",raw,to+92*data))
        result.update(definition_index=data,name=n,namespace=ns)
    if kind==0x1d:
        element=nso.ptr(ptr)
        ed,eb=struct.unpack("<QI",nso.read(element,12))
        result.update(element_kind=(eb>>16)&255,element_entry_rva=element)
    return result

def byte_array(t):
    return t.get("kind")==0x1d and t.get("element_kind")==0x05 and not t.get("byref",False)

def argument_registers(sig):
    # AAPCS64 integer/reference parameters only. Stop before unsupported
    # aggregate, floating-point or by-ref parameter allocation.
    out=[];slot=0 if sig["is_static"] else 1
    for p in sig["parameters"]:
        t=p["type"]
        if t.get("byref") or t["kind"] not in (2,3,4,5,6,7,8,9,10,11,14,18,24,25,28,29):
            break
        if slot>=8:break
        if byte_array(t):
            out.append(dict(ordinal=p["ordinal"],name=p["name"],register="x"+str(slot)))
        slot+=1
    return out

def signatures(nso,raw,meta,reg,entries):
    from bdsp_roaming_signature_audit import signature
    out={}
    for pc,name in TARGETS.items():
        aliases=[a for a in entries.get(pc,[]) if a["name"]==name and
                 a["owner"]==("PlayerWork" if pc>=47000000 else "SaveSystem")]
        if not aliases:raise ValueError("target identity drift")
        rows=[]
        for a in aliases:
            s=signature(raw,a)
            s["return_type"]=describe_type(nso,raw,meta,reg,s["return_type_index"])
            for p in s["parameters"]:p["type"]=describe_type(nso,raw,meta,reg,p["type_index"])
            s["byte_array_register_candidates"]=argument_registers(s)
            rows.append(s)
        out[pc]=rows
    return out

def trace_origin(ops,definitions,calls,register,site,depth=8,path=()):
    """Trace full-width register copies. Stop at calls, loads and unknowns.
    A direct call's X0 is only a potential return value, never proof of Byte[].
    definitions(reg, site) returns may-reaching definitions before site.
    """
    key=(register,site)
    if key in path or depth<=0:
        return dict(register=register,site=site,status="cycle_or_depth_limit")
    sites=definitions(register,site)
    if sites is None:
        return dict(register=register,site=site,status="no_direct_cfg_path")
    branches=[]
    for pc in sorted(sites):
        if pc==-1:
            branches.append(dict(status="entry_live_in"));continue
        op,args=ops[pc]
        node=dict(site=pc,operation=op,operands=args)
        copy=re.fullmatch(r"(x(?:[0-9]|[12][0-9]|30)), (x(?:[0-9]|[12][0-9]|30)|xzr)",args)
        if op=="mov" and copy and copy[1]==register:
            src=copy[2]
            if src=="xzr":node["status"]="null_constant"
            else:
                node["status"]="register_copy"
                node["source"]=trace_origin(ops,definitions,calls,src,pc,depth-1,path+(key,))
        elif op in ("bl","blr"):
            node["status"]="possible_return_value" if register=="x0" else "caller_saved_clobber"
            node["call_targets"]=calls.get(pc,[])
        elif op.startswith(("ldr","ldur","ldp")):
            node["status"]="memory_load_unresolved"
        else:node["status"]="unresolved_definition"
        branches.append(node)
    return dict(register=register,site=site,status="bounded_may_definitions",
                alternatives=branches)

def audit(nso,raw,meta,reg,entries):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    sigs=signatures(nso,raw,meta,reg,entries)
    seg=nso.segments[0];starts=sorted(entries)
    refs=list(direct_refs(seg["data"],seg["rva"],set(TARGETS)))
    for r in refs:r["owner_candidate"]=owner_of(r["site"],starts,entries)
    roots={r["owner_candidate"]["entry"] for r in refs if r["owner_candidate"]}
    if len(roots)>256:raise ValueError("save caller budget")
    rows={w["root"]:w for w in inspect(nso,entries,roots)}
    cache={};evidence=[]
    for r in refs:
        owner=r["owner_candidate"]
        if not owner:
            evidence.append(r|dict(status="no_owner_candidate"));continue
        root=owner["entry"];row=rows[root]
        if root not in cache:
            code=nso.read(root,row["window_bytes"])
            if hashlib.sha256(code).hexdigest()!=row["sha256"]:raise ValueError("window hash drift")
            ins=list(md.disasm(code,root));cache[root]=(ins,{i.address:i for i in ins},{})
        ins,ops,defs=cache[root]
        if r["site"] not in ops:
            evidence.append(r|dict(status="outside_decoded_window"));continue
        args=[]
        for s in sigs[r["target"]]:
            for p in s["byte_array_register_candidates"]:
                regname=p["register"]
                if regname not in defs:defs[regname]=reaching_defs(ins,root,regname)
                sites=defs[regname].get(r["site"])
                values=[]
                for pc in sorted(sites or []):
                    if pc==-1:values.append(dict(entry_live_in=True));continue
                    i=ops[pc]
                    values.append(dict(site=pc,operation=i.mnemonic,operands=i.op_str,
                        call_targets=[c for c in row["calls"] if c["site"]==pc]))
                def definitions(r,at):
                    if r not in defs:defs[r]=reaching_defs(ins,root,r)
                    return defs[r].get(at)
                origin=trace_origin({pc:(i.mnemonic,i.op_str) for pc,i in ops.items()},
                    definitions,{c["site"]:[c] for c in row["calls"]},regname,r["site"])
                args.append(p|dict(reaching_definitions=values,entry_path_found=sites is not None,
                                   transitive_origin=origin))
        evidence.append(r|dict(status="decoded",owner_window_sha256=row["sha256"],argument_candidates=args,
            preceding=[i for i in row["instructions"] if r["site"]-96<=i["site"]<=r["site"]],
            indirect_branches=row["indirect"],complete_provenance_verified=False))
    return dict(schema="BDSP.SavePayloadCallers.V1",signatures=sigs,callers=evidence,
                counts=dict(Counter(str(r["target"]) for r in refs)),
                native_disk_offsets_verified=False,actual_save_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("fields","modules","output"):p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    entries,modules,skipped=cross_image_entries(nso,raw,meta,read(a.modules))
    if skipped or len(modules)!=45:raise ValueError("module coverage")
    reg,=read(a.fields)["field_offset_candidates"]
    result=audit(nso,raw,meta,reg,entries)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(signatures=result["signatures"],counts=result["counts"],
        callers=[dict(site=r["site"],target=r["target"],owner=r["owner_candidate"],
            arguments=r.get("argument_candidates",[]),status=r["status"]) for r in result["callers"]],
        native_disk_offsets_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":main()
