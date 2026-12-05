"""Resolve the original battle result fields, enum candidates and jump tables."""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from bdsp_nso_codegen import NSO,load
from bdsp_static_inventory import fetch
from bdsp_metadata_images import bind
from bdsp_native_rng_replay import OBJ,execute

ROOT=46383280
HASH="4765b24e0e609113c93a9a1d66f4f8923645b4added6cd887bc5bcc9e7060d1b"
TABLES=((0x3ddab08,4,1,46385620,46385584,46386260,"x8"),
        (0x3ddab0c,7,2,46385520,46385488,46385564,"x19"))
ANCHORS={46384372:("ldr","w8, [x25, #0xd4]"),46384376:("cmp","w8, #5"),
    46384380:("b.ne","#0x2c3ca8c"),46385484:("ldr","w19, [x25, #0xd4]"),
    46385508:("ldrh","w10, [x8, x19, lsl #1]"),46385516:("br","x9"),
    46385608:("ldrb","w12, [x10, x8]"),46385616:("br","x11"),
    46386312:("ldr","w8, [x25, #0xd4]"),46386316:("cmp","w8, #1"),
    46386320:("b.eq","#0x2c3cd10")}
VALUES=tuple(range(10))+(0xffffffff,)
EXPECTED_BOUNDARIES=4*len(VALUES)

def metadata_fields(raw,meta,nso,registration,report,enums):
    so,ss=struct.unpack_from("<II",raw,24);strings=raw[so:so+ss]
    to,ts=struct.unpack_from("<II",raw,160);fo,fs=struct.unpack_from("<II",raw,96)
    if ts!=meta["type_count"]*92 or fs%12:raise ValueError("metadata table layout")
    def name(i):
        if not 0<=i<len(strings):raise ValueError("name index")
        end=strings.find(b"\0",i)
        if end<0:raise ValueError("name terminator")
        return strings[i:end].decode("utf-8")
    enum_by_index={e["index"]:e for e in enums["enums"]}
    enum_by_type={}
    for ti,e in enum_by_index.items():
        typ=struct.unpack_from("<i",raw,to+92*ti+8)[0]
        enum_by_type.setdefault(typ,[]).append(e)
    types=[]
    for ti in range(meta["type_count"]):
        p=to+92*ti
        n,ns=map(name,struct.unpack_from("<II",raw,p))
        if n!="BATTLE_SETUP_PARAM":continue
        first=struct.unpack_from("<i",raw,p+36)[0];count=struct.unpack_from("<H",raw,p+72)[0]
        if not 0<=first<=fs//12-count:raise ValueError("field range")
        ptr=nso.ptr(registration["field_offset_table"]+8*ti)
        fields=[]
        for ordinal,fi in enumerate(range(first,first+count)):
            off=struct.unpack("<i",nso.read(ptr+4*ordinal,4))[0]
            ni,typ,token=struct.unpack_from("<IiI",raw,fo+12*fi)
            if off in (0x10,0x14,0xd4,0xda,0x158):
                fields.append(dict(offset=off,name=name(ni),type_index=typ,token=token,
                    enum_candidates=enum_by_type.get(typ,[])))
        types.append(dict(type_index=ti,namespace=ns,name=n,fields=fields))
    if not types:raise ValueError("battle setup metadata missing")
    setter,=[w for w in report["windows"] if w["rva"]==32542992]
    sig,=[a for a in setter["aliases"] if a["name"]=="SetMovePokeData_Status"]
    status,=[p for p in sig["parameters"] if p["name"]=="status"]
    return dict(battle_setup_types=types,status_type_index=status["type_index"],
        status_enum_candidates=enum_by_type.get(status["type_index"],[]),
        exact_runtime_type_binding_verified=False)

def audit(nso,report):
    w,=[w for w in report["windows"] if w["rva"]==ROOT]
    code=nso.read(ROOT,w["window_bytes"])
    if w["sha256"]!=HASH or hashlib.sha256(code).hexdigest()!=HASH:raise ValueError("OnPostBattle window drift")
    ops={i["site"]:(i["operation"],i["operands"]) for i in w["operands"]}
    if any(ops.get(k)!=v for k,v in ANCHORS.items()):raise ValueError("battle dispatch anchor drift")
    windows={ROOT:code};tables=[];cases=[]
    for addr,count,width,base,start,fallback,reg in TABLES:
        data=nso.read(addr,count*width)
        targets=[base+4*v[0] for v in struct.iter_unpack("<"+("B" if width==1 else "H"),data)]
        if any(not ROOT<=t<ROOT+len(code) for t in targets+[fallback]):raise ValueError("jump target outside window")
        for value in VALUES:
            expected=targets[value] if value<count else fallback
            r,_=execute(windows,start,bytes(512),(0,0,0),extra_registers={reg:value},
                extra_data={addr:data},stop_before=set(targets+[fallback]))
            if r["status"]!="reached_boundary" or r["boundary_rva"]!=expected:raise ValueError(f"jump table replay mismatch {addr:x}/{value}: {r}")
            cases.append(dict(kind="jump_table",table=addr,value=value,target=expected))
        tables.append(dict(address=addr,entry_width=width,entry_count=count,sha256=hashlib.sha256(data).hexdigest(),
            targets=[dict(value=i,target=t,first_instruction=ops[t]) for i,t in enumerate(targets)],
            fallback=fallback))
    for value in VALUES:
        obj=bytearray(512);struct.pack_into("<I",obj,0xd4,value)
        for start,yes,no,predicate in ((46384372,46384384,46385804,value==5),
                                      (46386312,46386448,46386324,value==1)):
            r,_=execute(windows,start,bytes(obj),(0,0,0),extra_registers={"x25":OBJ},stop_before=(yes,no))
            expected=yes if predicate else no
            if r["status"]!="reached_boundary" or r["boundary_rva"]!=expected:raise ValueError("battle guard replay mismatch")
            cases.append(dict(kind="guard",entry=start,value=value,target=expected))
    return dict(tables=tables,cases=cases,matched=len(cases),expected=EXPECTED_BOUNDARIES,
        capture_entry_value=5,persistence_skip_value=1,synthetic_inputs=True,
        full_battle_dispatch_verified=False,runtime_lifecycle_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save",type=Path,required=True);p.add_argument("--fields",type=Path,required=True)
    p.add_argument("--enums",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    read=lambda p:json.loads(p.read_text(encoding="utf-8"))
    report=read(a.save);registration,=read(a.fields)["field_offset_candidates"]
    if registration["anchor_matches"]!=6:raise ValueError("registration evidence")
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    result=audit(nso,report)
    result["metadata"]=metadata_fields(raw,meta,nso,registration,report,read(a.enums))
    if result["matched"]!=EXPECTED_BOUNDARIES:raise ValueError("coverage")
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!="cases"},sort_keys=True),flush=True)
if __name__=="__main__":main()
