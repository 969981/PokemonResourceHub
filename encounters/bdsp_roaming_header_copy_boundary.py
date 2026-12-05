"""Original individual serialization call-argument witnesses, not full codec execution."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,execute

SER=38422144
DES=38422016
ENC=38454032
MEMCPY=40497808
A,C,D,K=0x80,0x180,0x400,0x600
CORE_SIZE=328
CALC_SIZE=16
SEEDS=(0,1,0x12345678,0x7fffffff,0xffffffff)

def fixture(seed):
    b=bytearray([0xa5])*2048
    struct.pack_into("<Q",b,A+24,OBJ+C)
    struct.pack_into("<Q",b,A+16,OBJ+K)
    struct.pack_into("<I",b,C+24,CORE_SIZE)
    struct.pack_into("<I",b,K+24,CALC_SIZE)
    struct.pack_into("<I",b,C+32,seed)
    struct.pack_into("<I",b,D,seed^0xffffffff)
    return bytes(b)

def pin_header(header):
    by={r["owner"]:r for r in header["types"]}
    fields=lambda n:{f["name"]:f for f in by[n]["fields"] if not f["is_static"]}
    h=fields("CoreDataHeader")
    if by["CoreDataHeader"]["registered_size_words"][:2]!=[24,8] or by["CoreData"]["registered_size_words"][:2]!=[344,328]:
        raise ValueError("header sizes drift")
    if [(h[k]["offset_candidate"],h[k]["type"]["kind"]) for k in ("personalRnd","_bitsA","checksum")]!=[(16,9),(20,7),(22,7)]:
        raise ValueError("header fields drift")
    a=fields("Accessor")
    if any(a[k]["offset_candidate"]!=off or a[k]["type"]["kind"]!=29 or a[k]["type"]["element_kind"]!=5 for k,off in (("m_pCoreData",24),("m_pCalcData",16))):
        raise ValueError("accessor storage drift")
    return dict(header_size=8,core_size=328,personal_rnd_offset=0,checksum_offset=6)

def windows(nso,report):
    rows={w["root"]:w for w in report["candidates"]}
    out={}
    for root in (SER,DES,ENC,38421632,38421520):
        row=rows[root];code=nso.read(root,row["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=row["sha256"]:raise ValueError("window hash drift")
        out[root]=code
    for root,sites in ((SER,{38422304,38422332,38422372}),(DES,{38422104})):
        calls=[c for c in rows[root]["calls"] if c["target"]==MEMCPY and any(a["owner"]=="UnsafeUtility" and a["name"]=="MemCpy" for a in c["aliases"])]
        if {c["site"] for c in calls}!=sites:raise ValueError("MemCpy identity drift")
    return out,rows

def boundary(code,start,stops,obj,regs=(0,0,0),extra=None):
    r,after=execute(code,start,obj,regs,extra_registers=extra,
        stop_before=stops,capture_registers=("x0","x1","x2","x19","x20","x21","x22"))
    if r["status"]!="reached_boundary":raise ValueError(f"boundary failed {start}: {r['status']} {r['last_rva']}")
    return r,after

def audit(nso,header,report):
    layout=pin_header(header)
    code,rows=windows(nso,report)
    cases=[]
    for seed in SEEDS:
        b=fixture(seed)
        # The pointer overload's known post-ASSERT approach selects the
        # core byte array data and the caller-provided input pointer.
        r,after=boundary(code,38422060,38422104,b,extra={"x19":OBJ+A,"x20":OBJ+D})
        args=r["captured_registers"]
        if after!=b or (args["x0"],args["x1"],args["x2"])!=(OBJ+C+32,OBJ+D,CORE_SIZE):
            raise ValueError("native deserialize core arguments mismatch")
        # Exercise the core and full output pointer selection independently,
        # stopping before the wrapper's stack epilogue.
        b2=bytearray(b);struct.pack_into("<I",b2,D+24,CORE_SIZE+CALC_SIZE);b2=bytes(b2)
        for start,end in ((38421672,38421700),(38421560,38421588)):
            q,unchanged=boundary(code,start,end,b2,extra={"x20":OBJ+D})
            if unchanged!=b2 or q["captured_registers"]["x1"]!=OBJ+D+32:
                raise ValueError("native output pointer selection mismatch")
        # After CalcChecksum, the original sets checksum at +6, reads
        # the leading word as the encode seed and forwards only body +8.
        chk=0x5a39
        q,after=boundary(code,38454164,38454180,b,regs=(chk,0,0),
            extra={"x21":OBJ+C+32,"x19":OBJ+C+40,"x20":320})
        expected=bytearray(b);struct.pack_into("<H",expected,C+38,chk)
        args=q["captured_registers"]
        if after!=bytes(expected) or (args["x0"],args["x1"],args["x2"])!=(OBJ+C+40,320,seed):
            raise ValueError("native core encoder arguments mismatch")
        # Run original serializer after its assertion up to the first
        # MemCpy. Keep the observed branch and args, no fake MemCpy.
        for full in (False,True):
            q,after=boundary(code,38422224,(38422304,38422332,38422372),b,
                extra={"x19":OBJ+A,"x21":OBJ+D,"x20":OBJ+D+CORE_SIZE if full else 0})
            args=q["captured_registers"]
            if after!=b:raise ValueError("serializer approach modified buffers")
            src,dst,size=args["x1"],args["x0"],args["x2"]
            first_core_copy=(src,dst,size)==(OBJ+C+32,OBJ+D,CORE_SIZE)
            cases.append(dict(seed=seed,full=full,copy_site=q["boundary_rva"],
                source=src-OBJ,destination=dst-OBJ,length=size,
                first_core_copy_supported=first_core_copy,
                inverse_core_copy_supported=True,body_encoder_arguments_supported=True))
    return dict(schema="BDSP.RoamingHeaderCopyBoundary.V1",layout=layout,cases=cases,
        forward_core_matches=sum(c["first_core_copy_supported"] for c in cases),
        reverse_core_matches=len(SEEDS),encoder_argument_matches=len(SEEDS),
        wrapper_pointer_matches=2*len(SEEDS),memcpy_execution_verified=False,
        full_encoder_verified=False,original_export_layout_verified=False,actual_save_verified=False,
        focused_windows=[dict(root=r,instructions=rows[r]["instructions"],calls=rows[r]["calls"]) for r in (SER,DES,ENC)])

def main():
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("header","candidates","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    nso=NSO(load(None));nso.dynamic()
    result=audit(nso,read(a.header),read(a.candidates))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
