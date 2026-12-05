"""Bounded native status-store and battle guard evidence.

All replay inputs are synthetic. Store slices do not prove full setter execution.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
from bdsp_roaming_battle_dispatch import ROOT, HASH
from bdsp_roaming_save_data_core import STRIDE, ARRAY_HEADER, OFFSETS

SETTERS=(32542784,32542992)
LEAGUE=32545424
LEAGUE_SITE=32545880
GUARDS={46384920:("#0x2c3c78c",47141728),
        46385948:("#0x2c3cb90",47141728),
        46386360:("#0x2c3cd10",47141728)}
REGS={0,1,2,8,9,*range(19,29)}

def branch_destination(operand):
    if not re.fullmatch(r"#0x[0-9a-f]+",operand):
        raise ValueError("invalid ARM64 branch operand")
    return int(operand[1:],16)

def store_shape(operand):
    m=re.fullmatch(r"w(\d+), \[x(\d+), (?:#(0x[0-9a-f]+|\d+)|x(\d+))\]",operand)
    if not m:return None
    src,base=int(m[1]),int(m[2])
    index=int(m[4]) if m[4] else None
    imm=int(m[3],0) if m[3] else None
    used=[src,base]+([index] if index is not None else [])
    if len(set(used))!=len(used) or not set(used)<=REGS:return None
    return dict(src=src,base=base,index=index,imm=imm)

def synthetic_registers(shape,index,value,obj):
    offset=ARRAY_HEADER+index*STRIDE+OFFSETS["EncountStatus"]
    if shape["index"] is not None:
        vals={shape["src"]:value,shape["base"]:obj,shape["index"]:offset}
    elif shape["imm"]==ARRAY_HEADER+OFFSETS["EncountStatus"]:
        vals={shape["src"]:value,shape["base"]:obj+index*STRIDE}
    else:return None
    return tuple(vals.get(i,0) for i in range(3)),{"x"+str(i):v for i,v in vals.items() if i>=3},offset

def checked_window(nso,w):
    code=nso.read(w["rva"],w["window_bytes"])
    if hashlib.sha256(code).hexdigest()!=w["sha256"]:raise ValueError("window hash drift")
    return code

def replay_store(nso,w,site,operand):
    from bdsp_native_rng_replay import OBJ,execute
    shape=store_shape(operand)
    if shape is None:return dict(site=site,operand=operand,supported=False,matched=0)
    code=checked_window(nso,w)
    rows=[]
    for index in range(3):
        for value in (0,1,2,3,255):
            regs=synthetic_registers(shape,index,value,OBJ)
            if regs is None:return dict(site=site,operand=operand,supported=False,matched=0)
            args,extra,offset=regs
            before=bytes([0xA5])*(ARRAY_HEADER+3*STRIDE)
            expected=bytearray(before);expected[offset]=value
            result,after=execute({w["rva"]:code},site,before,args,extra_registers=extra,stop_before=site+4)
            if result["status"]!="reached_boundary" or after!=bytes(expected):
                raise ValueError("native byte-store slice mismatch")
            rows.append(dict(index=index,value=value,offset=offset,changed_bytes=result["changed_bytes"]))
    return dict(site=site,operand=operand,supported=True,matched=len(rows),cases=rows,
                synthetic_address_context=True,full_setter_verified=False)

def audit(nso,report):
    from bdsp_native_rng_replay import execute
    windows={w["rva"]:w for w in report["windows"]}
    setters=[]
    for root in (*SETTERS,LEAGUE):
        w=windows[root];checked_window(nso,w)
        if root in SETTERS and not any(a["name"]=="SetMovePokeData_Status" for a in w["aliases"]):
            raise ValueError("setter identity")
        stores=[i for i in w["operands"] if i["operation"]=="strb"]
        if root==LEAGUE:
            stores=[i for i in stores if i["site"]==LEAGUE_SITE]
            if len(stores)!=1 or stores[0]["operands"]!="w26, [x8, x23]":
                raise ValueError("league store anchor drift")
        replays=[replay_store(nso,w,i["site"],i["operands"]) for i in stores]
        setters.append(dict(rva=root,aliases=w["aliases"],stores=replays,
            operands=w["operands"] if root in SETTERS else [],
            direct_calls=w["direct_calls"]))
    league=setters[-1]["stores"][0]
    if league["matched"]!=15:raise ValueError("league store coverage")
    w=windows[ROOT];code=checked_window(nso,w)
    if w["sha256"]!=HASH:raise ValueError("battle root hash")
    ops={i["site"]:(i["operation"],i["operands"]) for i in w["operands"]}
    calls={i["site"]:i for i in w["direct_calls"]}
    guards=[]
    for site,(dest,callee) in GUARDS.items():
        if ops.get(site)!=("tbz",f"w0, #0, {dest}") or calls.get(site-4,{}).get("target")!=callee:
            raise ValueError("guard anchor drift")
        destination=branch_destination(dest)
        for value in (0,1,2,3):
            expected=destination if value&1==0 else site+4
            r,_=execute({ROOT:code},site,bytes(128),(value,0,0),stop_before=(destination,site+4))
            if r["status"]!="reached_boundary" or r["boundary_rva"]!=expected:
                raise ValueError("guard replay mismatch")
            guards.append(dict(site=site,producer_call=calls[site-4],value=value,target=expected))
    producer=windows[47141728]
    checked_window(nso,producer)
    if not producer["aliases"]:raise ValueError("guard producer lacks metadata identity")
    return dict(schema="BDSP.RoamingStatusStoreAudit.V1",setters=setters,
                league_store_matches=league["matched"],guard_matches=len(guards),guards=guards,
                producer_window=producer,full_runtime_lifecycle_verified=False,
                full_setter_execution_verified=False,disk_serialization_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();nso=NSO(load(None));nso.dynamic()
    result=audit(nso,json.loads(a.save.read_text()))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(league_store_matches=result["league_store_matches"],guard_matches=result["guard_matches"],
          setters=[dict(rva=s["rva"],stores=s["stores"],operands=s["operands"],direct_calls=s["direct_calls"]) for s in result["setters"]],
          guard_producer=result["guards"][0]["producer_call"],
          producer_window=result["producer_window"],full_setter_execution_verified=False),sort_keys=True),flush=True)

if __name__=="__main__":main()
