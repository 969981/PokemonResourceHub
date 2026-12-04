"""Pinned native save preparation call boundaries and index constructor replay.
Synthetic local replay stops before calls; no native serialization is assumed.
"""
import argparse
import json
import hashlib
from pathlib import Path
import struct
from bdsp_roaming_save_identity import cross_image_entries,inspect
from bdsp_roaming_save_provenance import direct_refs,owner_of
from bdsp_roaming_marshal_graph import raw_window
from bdsp_roaming_focused_fields import origins
from bdsp_roaming_hash_index_audit import require,window
from bdsp_native_rng_replay import OBJ,STACK,PAGE,execute

PREPARE=24326088
CONVERT=27837168
HASH=47103984
CTOR=26946672
PLAYER_CTOR=47146656
PATHS=((47103744,47103824,47103940),(47105024,47105120,47105236))

def expected_ops(start):
    return {start:("add","x1, x19, #0x18"),
            start+4:("mov","w2, #0x7b8"),
            start+8:("add","x0, sp, #8"),
            start+12:("add","x20, x19, #0x820"),
            start+16:("bl","#0x1732fc8"),
            start+20:("add","x1, sp, #8"),
            start+24:("mov","x0, x19"),
            start+28:("mov","x2, x20"),
            start+32:("mov","x3, x21"),
            start+36:("bl","#0x1a8c2f0"),
            start+40:("mov","x1, x20"),
            start+44:("bl","#0x2cebff0"),
            start+52:("ldr","x20, [x19, #0x820]")}

def validate_fields(focused):
    fields={(f["definition_index"],f["field"],f["offset"],f["type"]["kind"],f["is_static"]) for f in focused["registered_field_candidates"]}
    if (4178,"_writeSrcBuffer",0x820,29,False) not in fields or (11072,"MP_SaveIndex",0x48,8,False) not in fields:
        raise ValueError("registered field drift")
    if {(r["root"],r["save_call"]) for r in focused["save_read_witnesses"]}!={(r,c) for r,_,c in PATHS}:
        raise ValueError("save path drift")

def boundary(nso,row,start,end,regs,expected,obj):
    result,after=execute(window(nso,row),start,obj,(0,0,0),
        extra_registers=regs,stop_before=end,capture_registers=tuple(expected))
    if result["status"]!="reached_boundary" or result["boundary_rva"]!=end or result["captured_registers"]!=expected or after!=obj:
        raise ValueError("native call boundary mismatch")
    return dict(start=start,callsite=end,observed=result["captured_registers"])

def replay_paths(nso,rows):
    out=[]
    for root,start,save in PATHS:
        row=rows[root]
        require(row,expected_ops(start))
        calls={c["site"]:c["target"] for c in row["calls"]}
        if any(calls.get(start+d)!=t for d,t in ((16,PREPARE),(36,CONVERT),(44,HASH))):
            raise ValueError("preparation callee drift")
        for marker in (0,0x1122334455667788,0xffffffffffffffff):
            obj=bytes([0xa5])*3072
            sp=STACK+4*PAGE-16
            a=boundary(nso,row,start,start+16,{"x19":OBJ},
                {"x0":sp+8,"x1":OBJ+0x18,"x2":0x7b8,"x20":OBJ+0x820},obj)
            b=boundary(nso,row,start+20,start+36,{"x19":OBJ,"x20":OBJ+0x820,"x21":marker},
                {"x0":OBJ,"x1":sp+8,"x2":OBJ+0x820,"x3":marker},obj)
            c=boundary(nso,row,start+40,start+44,{"x20":OBJ+0x820},
                {"x1":OBJ+0x820},obj)
            out.append(dict(root=root,marker=marker,prepare=a,convert=b,hash=c,
                            callee_execution_verified=False))
    return out

def replay_index(nso,row):
    require(row,{26946928:("mov","w8, #-1"),26946932:("str","w8, [x19, #0x48]")})
    out=[]
    for fill in (0,0x55,0xa5,0xff):
        obj=bytes([fill])*128
        expected=bytearray(obj);struct.pack_into("<i",expected,0x48,-1)
        r,after=execute(window(nso,row),26946928,obj,(0,0,0),
            extra_registers={"x19":OBJ},stop_before=26946936,capture_registers=("x8",))
        if r["status"]!="reached_boundary" or r["boundary_rva"]!=26946936 or after!=bytes(expected) or r["captured_registers"]["x8"]!=0xffffffff:
            raise ValueError("index initialization replay mismatch")
        out.append(dict(fill=fill,value=struct.unpack_from("<i",after,0x48)[0],changed_bytes=r["changed_bytes"]))
    return out

def audit(nso,entries,focused):
    validate_fields(focused)
    roots={r for r,_,_ in PATHS}|{CTOR,PLAYER_CTOR}
    rows={w["root"]:w for w in inspect(nso,entries,roots)}
    paths=replay_paths(nso,rows);index=replay_index(nso,rows[CTOR])
    ctor=rows[PLAYER_CTOR]
    require(ctor,{47146944:("str","x1, [x19, #0x820]")})
    starts=sorted(entries);seg=nso.segments[0]
    refs=list(direct_refs(seg["data"],seg["rva"],{PREPARE,CONVERT}))
    for r in refs:r["owner_candidate"]=owner_of(r["site"],starts,entries)
    helpers=[]
    for pc in (PREPARE,CONVERT):
        row=inspect(nso,entries,[pc])[0] if pc in entries else raw_window(nso,entries,starts,pc)
        helpers.append(row)
    return dict(schema="BDSP.SavePreparation.V1",path_replays=paths,index_replays=index,
        buffer_constructor=dict(site=47146944,origins=origins(nso,ctor,47146944,["x1","x19"]),
            preceding=[i for i in ctor["instructions"] if 47146848<=i["site"]<=47146944]),
        helper_windows=helpers,helper_reference_count=len(refs),helper_references=refs,
        native_serialization_verified=False,native_disk_offsets_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("focused","modules","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");nso=NSO(load(None));nso.dynamic()
    entries,modules,skipped=cross_image_entries(nso,raw,bind(raw),read(a.modules))
    if skipped or len(modules)!=45:raise ValueError("module coverage")
    result=audit(nso,entries,read(a.focused))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(path_replays=result["path_replays"],index_replays=result["index_replays"],
        buffer_constructor=result["buffer_constructor"],helper_windows=result["helper_windows"],
        helper_reference_count=result["helper_reference_count"],native_disk_offsets_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":main()
