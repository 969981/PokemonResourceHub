"""Pinned native MD5 argument and MovePokemonIndex lifecycle evidence.

Read-only synthetic reference; no game save is written. The version-size
table and live marshalling type must be recovered before accepting a file.
"""
import argparse
import hashlib
import hmac
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,execute
from bdsp_roaming_save_identity import cross_image_entries,inspect
from bdsp_roaming_save_provenance import direct_refs,owner_of

HASH_OFFSET=0xe9818
HASH_LENGTH=16
FIELD_OFFSET=0x84
GET=47141936
SET=47142048

def verify_reference(data,length):
    if type(length) is not int or not HASH_OFFSET+HASH_LENGTH<=length<=len(data):
        raise ValueError("explicit hash range required")
    saved=data[HASH_OFFSET:HASH_OFFSET+HASH_LENGTH]
    m=hashlib.md5(usedforsecurity=False)
    m.update(data[:HASH_OFFSET]);m.update(bytes(HASH_LENGTH))
    m.update(data[HASH_OFFSET+HASH_LENGTH:length])
    return hmac.compare_digest(saved,m.digest())

def window(nso,row):
    code=nso.read(row["root"],row["window_bytes"])
    if hashlib.sha256(code).hexdigest()!=row["sha256"]:raise ValueError("window hash drift")
    return {row["root"]:code}

def require(row,expected):
    ops={i["site"]:(i["operation"],i["operands"]) for i in row["instructions"]}
    for pc,op in expected.items():
        if ops.get(pc)!=op:raise ValueError(f"operand drift {pc}")

def hash_audit(nso,rows):
    gen=rows[47103984];verify=rows[47102464]
    for row in (gen,verify):
        named={(a["owner"],a["name"]) for c in row["calls"] for a in c["aliases"]}
        if not {("MD5CryptoServiceProvider",".ctor"),("HashAlgorithm","ComputeHash"),("Array","Clear")}<=named:
            raise ValueError("MD5 call identity")
    require(gen,{47104072:("mov","w1, #0x9818"),47104076:("movk","w1, #0xe, lsl #16"),
        47104080:("mov","w2, #0x10"),47104084:("mov","x3, xzr"),
        47104200:("mov","w3, w0"),47104212:("mov","w2, wzr"),
        47104228:("mov","w3, #0x9818"),47104232:("movk","w3, #0xe, lsl #16")})
    require(verify,{47102736:("mov","w1, #0x9818"),47102740:("movk","w1, #0xe, lsl #16"),
        47102768:("mov","w1, #0x9818"),47102772:("movk","w1, #0xe, lsl #16"),
        47102800:("mov","w2, wzr"),47102804:("mov","w3, w23")})
    cases=[]
    # Stop before the library call: verify argument construction, not its execution.
    for row,start,end,expected in ((gen,47104072,47104088,{"x1":HASH_OFFSET,"x2":16,"x3":0}),
            (verify,47102736,47102764,{"x1":HASH_OFFSET,"x3":0,"x4":16}),
            (verify,47102768,47102788,{"x1":HASH_OFFSET,"x2":16,"x3":0}),
            (gen,47104200,47104220,{"x2":0,"x3":0x123456,"x4":0}),
            (verify,47102792,47102812,{"x2":0,"x3":0x123456,"x4":0})):
        r,_=execute(window(nso,row),start,bytes(128),(0x123456,0xffffffffffffffff,0xffffffffffffffff),
            extra_registers={"x19":OBJ,"x21":OBJ+32,"x22":OBJ+64,"x23":0x123456},
            stop_before=end,capture_registers=tuple(expected))
        if r["status"]!="reached_boundary" or r["captured_registers"]!=expected:
            raise ValueError("native hash argument mismatch")
        cases.append(dict(site=end,expected=expected,observed=r["captured_registers"]))
    # The original verifier reconstructs the first four bytes little-endian.
    versions=[]
    for version in (0,1,36,37,38,0x12345678,0x7fffffff,0x80000000,0xffffffff):
        obj=bytearray(128);struct.pack_into("<I",obj,0x20,version)
        r,after=execute(window(nso,verify),47102548,bytes(obj),(0,0,0),
            extra_registers={"x19":OBJ},stop_before=47102584,capture_registers=("x20",))
        if r["status"]!="reached_boundary" or r["captured_registers"]["x20"]&0xffffffff!=version or after!=bytes(obj):
            raise ValueError("native version decode mismatch")
        versions.append(dict(raw=version,decoded_low32=r["captured_registers"]["x20"]&0xffffffff))
    return dict(algorithm="MD5",hash_offset=HASH_OFFSET,hash_length=HASH_LENGTH,
        call_argument_cases=cases,version_cases=versions,version_table_verified=False,
        marshal_size_verified=False,complete_native_hash_execution_verified=False)

def index_audit(nso,rows,identity,entries):
    fields=identity["static_field84_candidates"]
    if len(fields)!=1 or fields[0]["name"]!="<MovePokemonIndex>k__BackingField" or fields[0]["kind"]!=8:
        raise ValueError("MovePokemonIndex identity drift")
    get,setter=rows[GET],rows[SET]
    require(get,{47142024:("ldr","w0, [x8, #0x84]")})
    require(setter,{47142140:("str","w19, [x8, #0x84]")})
    cases=[]
    for value in (0,1,2,0x7fffffff,0x80000000,0xffffffff):
        obj=bytes([0xa5])*256
        expected=bytearray(obj);struct.pack_into("<I",expected,FIELD_OFFSET,value)
        r,after=execute(window(nso,setter),47142140,obj,(0,0,0),extra_registers={"x8":OBJ,"x19":value},stop_before=47142144)
        if r["status"]!="reached_boundary" or after!=bytes(expected):raise ValueError("index store")
        r,after=execute(window(nso,get),47142024,after,(0,0,0),extra_registers={"x8":OBJ},stop_before=47142028)
        if r["status"]!="reached_boundary" or r["return_u32"]!=value or after!=bytes(expected):raise ValueError("index read")
        cases.append(dict(value=value,readback=r["return_u32"],is_move_pokemon=value<0x80000000))
    seg=nso.segments[0];starts=sorted(entries)
    refs=list(direct_refs(seg["data"],seg["rva"],{GET,SET}))
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    for ref in refs:
        ref["owner_candidate"]=owner_of(ref["site"],starts,entries)
        begin=max(seg["rva"],ref["site"]-24)
        ref["preceding_operands"]=[dict(site=i.address,operation=i.mnemonic,operands=i.op_str)
            for i in md.disasm(nso.read(begin,ref["site"]-begin),begin)]
    return dict(field=fields[0],cases=cases,direct_references=refs,complete_lifecycle_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("identity","modules","output"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    identity=read(a.identity);rows={w["root"]:w for w in identity["windows"]}
    entries,modules,skipped=cross_image_entries(nso,raw,meta,read(a.modules))
    if skipped or len(modules)!=45:raise ValueError("cross-image coverage drift")
    hashes=hash_audit(nso,rows)
    indexes=index_audit(nso,rows,identity,entries)
    result=dict(schema="BDSP.RoamingHashIndexAudit.V1",hash=hashes,index=indexes,actual_save_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(hash=hashes,index_cases=len(indexes["cases"]),index_refs=indexes["direct_references"],
        actual_save_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":main()
