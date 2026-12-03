"""Native roaming setter index/bounds and IsMovePokemon value-slice audit.

Synthetic live-ins are explicit. No full getter, setter, or save execution claimed.
"""
import argparse
import json
from pathlib import Path
import struct
import hashlib
from bdsp_native_rng_replay import OBJ,execute
from bdsp_roaming_save_data_core import STRIDE,ARRAY_HEADER,OFFSETS
from bdsp_roaming_status_store_audit import checked_window

def is_move_pokemon(raw):
    if type(raw) is not int or not 0<=raw<=0xffffffff:raise ValueError("u32")
    return raw < 0x80000000

def species_index(species):
    return {481:0,488:1}.get(species)

def valid_index(index,length):
    return 0<=index<length

def require_ops(w,expected):
    ops={i["site"]:(i["operation"],i["operands"]) for i in w["operands"]}
    for site,op in expected.items():
        if ops.get(site)!=op:raise ValueError(f"operand drift at {site}")

def audit(nso,report):
    windows={w["rva"]:w for w in report["windows"]}
    g=windows[47141728];gc=checked_window(nso,g)
    if not any(a["name"]=="get_IsMovePokemon" and a["type_name"]=="PlayerWork" for a in g["aliases"]):
        raise ValueError("getter identity")
    require_ops(g,{47141912:("ldr","w8, [x8, #0x84]"),47141916:("mvn","w8, w8"),47141924:("lsr","w0, w8, #0x1f")})
    getter=[]
    for raw in (0,1,2,481,488,0x7fffffff,0x80000000,0xfffffffe,0xffffffff):
        obj=bytearray(256);struct.pack_into("<I",obj,0x84,raw)
        r,after=execute({g["rva"]:gc},47141912,bytes(obj),(0,0,0),extra_registers={"x8":OBJ},
            stop_before=47141928,capture_object_reads=True,entry_stack_bytes=0x20)
        if r["status"]!="reached_boundary" or r["return_u32"]!=int(is_move_pokemon(raw)) or after!=bytes(obj):
            raise ValueError("getter slice mismatch")
        if not any(x["offset"]==0x84 and x["width"]==4 for x in r["object_reads"]):raise ValueError("getter read evidence")
        getter.append(dict(raw=raw,result=r["return_u32"]))
    s=windows[32542784];sc=checked_window(nso,s)
    require_ops(s,{32542808:("cmp","w0, #0x1e1"),32542816:("cmp","w0, #0x1e8"),
        32542824:("mov","w20, #1"),32542952:("mov","w20, wzr")})
    species=[]
    for sp in (0,1,480,481,482,487,488,489,0xffffffff):
        expected=species_index(sp)
        r,_=execute({s["rva"]:sc},32542808,bytes(128),(sp,0,0),
            extra_registers={"x20":0xdeadbeef},stop_before=(32542828,32542956,32542932),capture_registers=("x20",))
        boundary={0:32542956,1:32542828,None:32542932}[expected]
        if r["status"]!="reached_boundary" or r["boundary_rva"]!=boundary or (expected is not None and r["captured_registers"]["x20"]!=expected):
            raise ValueError("species dispatch mismatch")
        species.append(dict(species=sp,index=expected,boundary=boundary))
    bounds=[]
    for root,start,end,fail in ((32542784,32542912,32542932,32542972),(32542992,32543104,32543128,32543148)):
        w=windows[root];code=checked_window(nso,w)
        for length in (0,1,2,3):
            for index in (0,1,2,3,0xffffffff):
                for state in (0,1,2,3):
                    obj=bytearray([0xa5])*(ARRAY_HEADER+3*STRIDE)
                    struct.pack_into("<I",obj,0x18,length)
                    expected=bytearray(obj)
                    ok=valid_index(index,length)
                    if ok:expected[ARRAY_HEADER+index*STRIDE+OFFSETS["EncountStatus"]]=state
                    r,after=execute({root:code},start,bytes(obj),(0,0,0),
                        extra_registers={"x8":OBJ,"x19":state,"x20":index},
                        stop_before=(end,fail),capture_object_reads=True)
                    if r["status"]!="reached_boundary" or r["boundary_rva"]!=(end if ok else fail) or after!=bytes(expected):
                        raise ValueError("native bounds/write slice mismatch")
                    if not any(x["offset"]==0x18 and x["width"]==4 for x in r["object_reads"]):
                        raise ValueError("array length read missing")
                    bounds.append(dict(root=root,length=length,index=index,state=state,write=ok))
    return dict(getter=getter,species=species,bounds=bounds,full_getter_verified=False,full_setter_verified=False)

SAVE_ROOTS={31323104:"Save",31323552:"MountSaveData",31323776:"SaveAsync",31324432:"Load",
31324592:"LoadCore",31325088:"LoadAsync",31325776:"ThreadLoop",47102032:"CustomLoadOperation",
47102464:"VerifySaveData",47103744:"CustomSaveOperation",47103984:"makeSaveDataHash",
47104480:"CustomLoadAsyncOperation",47105024:"CustomSaveAsyncOperation",47107472:"OnPreSave",
47108560:"DataSave",47109760:"SaveAsync",47109888:"DataLoad",47110016:"LoadAsync",
47130576:"set_Enc_SV_Data",47130688:"get_Enc_SV_Data"}

def save_chain(nso,names,module):
    from bisect import bisect_right
    from collections import defaultdict
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    entries=defaultdict(list)
    for rid,m in names.items():
        pc=nso.ptr(module["method_table_rva"]+8*(rid-1))
        if pc and nso.in_text(pc):entries[pc].append(m)
    starts=sorted(entries);md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    rows=[]
    for root,name in SAVE_ROOTS.items():
        if not any(a["name"]==name for a in entries[root]):raise ValueError("save root identity")
        j=bisect_right(starts,root)
        size=min(8192,starts[j]-root) if j<len(starts) else 4096
        code=nso.read(root,size)
        calls=[];indirect=[];field_access=[]
        for i in md.disasm(code,root):
            if i.mnemonic in ("bl","b") and i.op_str.startswith("#0x"):
                dest=int(i.op_str[1:],16)
                if i.mnemonic=="bl" or not root<=dest<root+size:
                    calls.append(dict(site=i.address,operation=i.mnemonic,target=dest,aliases=entries.get(dest,[])))
            elif i.mnemonic in ("blr","br"):
                indirect.append(dict(site=i.address,operation=i.mnemonic,operands=i.op_str))
            if i.mnemonic.startswith(("ldr","str","ldp","stp")) and any(t in i.op_str for t in ("#0x258]","#0x50]","#0x84]")):
                field_access.append(dict(site=i.address,operation=i.mnemonic,operands=i.op_str))
        rows.append(dict(root=root,aliases=entries[root],window_bytes=size,sha256=hashlib.sha256(code).hexdigest(),
            calls=calls,indirect=indirect,field_offset_candidates=field_access,function_boundary_verified=False))
    return rows

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    from bdsp_native_call_windows import all_method_names
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("save","mapping","output"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    nso=NSO(load(None));nso.dynamic()
    result=audit(nso,read(a.save))
    raw,_=fetch("metadata");module,=read(a.mapping)["candidates"]
    chain=save_chain(nso,all_method_names(raw,bind(raw)),module)
    result["save_chain"]=chain
    result["disk_serialization_verified"]=False
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(getter_matches=len(result["getter"]),species_matches=len(result["species"]),
        bounds_matches=len(result["bounds"]),save_roots=len(chain),
        save_calls=[dict(root=r["root"],calls=[c for c in r["calls"] if c["aliases"]],
            indirect_count=len(r["indirect"]),field_offset_candidates=r["field_offset_candidates"]) for r in chain],
        disk_serialization_verified=False),sort_keys=True),flush=True)

if __name__=="__main__":main()
