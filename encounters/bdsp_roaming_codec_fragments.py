"""Native codec primitive differential and composed copy-boundary witnesses.

A host copy models the external MemCpy contract only after the original
argument fragment has executed. No native MemCpy execution is asserted.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,execute
from bdsp_roaming_header_copy_boundary import A,C,D,K,CORE_SIZE,CALC_SIZE,SEEDS,SER,DES,fixture,boundary,windows
from bdsp_roaming_save_identity import cross_image_entries,inspect
from bdsp_roaming_signature_audit import signature
from bdsp_save_payload_callers import describe_type

CHECK=33891424
ENCODE=33891536
DECODE=33891616

def checksum(data):
    if len(data)%2:raise ValueError("even length required")
    return sum(x[0] for x in struct.iter_unpack("<H",data))&0xffff

def crypt(data,seed):
    if len(data)%2 or type(seed) is not int or not 0<=seed<=0xffffffff:
        raise ValueError("invalid word stream")
    out=bytearray(data)
    for i in range(0,len(out),2):
        seed=(0x41c64e6d*seed+0x6073)&0xffffffff
        v=struct.unpack_from("<H",out,i)[0]^(seed>>16)
        struct.pack_into("<H",out,i,v)
    return bytes(out)

def host_copy(obj,args):
    dst,src,count=(args[k]-OBJ if k!="x2" else args[k] for k in ("x0","x1","x2"))
    if count<=0 or min(src,dst)<0 or max(src,dst)+count>len(obj) or max(src,dst)<min(src,dst)+count:
        raise ValueError("unsafe synthetic copy")
    out=bytearray(obj);out[dst:dst+count]=obj[src:src+count]
    return bytes(out)

def copy_cases(nso,report,prior):
    if (prior["forward_core_matches"],prior["reverse_core_matches"],prior["encoder_argument_matches"],prior["wrapper_pointer_matches"])!=(10,5,5,10):
        raise ValueError("prior boundary evidence")
    code,rows=windows(nso,report)
    cases=[]
    for seed in SEEDS:
        obj=bytearray(fixture(seed))
        for i in range(4,CORE_SIZE):obj[C+32+i]=(i*37+seed)&255
        for i in range(CALC_SIZE):obj[K+32+i]=(i*11+seed+3)&255
        core=bytes(obj[C+32:C+32+CORE_SIZE]);calc=bytes(obj[K+32:K+32+CALC_SIZE])
        obj[D:D+CORE_SIZE+CALC_SIZE]=bytes([0x3c])*(CORE_SIZE+CALC_SIZE)
        for full in (False,True):
            b=bytes(obj)
            extra={"x19":OBJ+A,"x21":OBJ+D,"x20":OBJ+D+CORE_SIZE if full else 0}
            r,after=boundary(code,38422224,38422372,b,extra=extra)
            args=r["captured_registers"]
            if after!=b or tuple(args[k] for k in ("x0","x1","x2"))!=(OBJ+D,OBJ+C+32,CORE_SIZE):
                raise ValueError("forward core arguments")
            copied=host_copy(after,args)
            if full:
                # Resume after the first call with only callee-saved
                # register live-ins, captured from the original fragment.
                saved={k:args[k] for k in ("x19","x20","x21","x22")}
                q,after=boundary(code,38422376,38422304,copied,extra=saved)
                a=q["captured_registers"]
                if after!=copied or tuple(a[k] for k in ("x0","x1","x2"))!=(OBJ+D+CORE_SIZE,OBJ+K+32,CALC_SIZE):
                    raise ValueError("forward calc arguments")
                copied=host_copy(after,a)
            want=bytearray(b);payload=core+calc if full else core
            want[D:D+len(payload)]=payload
            if copied!=bytes(want):raise ValueError("composed export mismatch")
            # Core import selects the original destination array and raw input.
            r,after=boundary(code,38422060,38422104,copied,extra={"x19":OBJ+A,"x20":OBJ+D})
            a=r["captured_registers"]
            if after!=copied or tuple(a[k] for k in ("x0","x1","x2"))!=(OBJ+C+32,OBJ+D,CORE_SIZE):
                raise ValueError("reverse core arguments")
            poisoned=bytearray(copied);poisoned[C+32:C+32+CORE_SIZE]=bytes(x^255 for x in core)
            restored=host_copy(bytes(poisoned),a)
            if restored!=copied:raise ValueError("composed core import mismatch")
            cases.append(dict(seed=seed,full=full,export_length=len(payload),
                header_matches=struct.unpack_from("<I",copied,D)[0]==seed,
                reference_copy_roundtrip=True,other_bytes_preserved=True))
    return cases

def reverse_full(nso,report,prior):
    """Test both inverse copies after poisoning both destination arrays.

    Original arguments are captured at the MemCpy boundary. The external
    copy is modeled by host_copy; assertion calls are not executed.
    """
    if prior["copy_matches"]!=10 or not all(c["reference_copy_roundtrip"] and c["header_matches"] for c in prior["copy_cases"]):
        raise ValueError("unaccepted forward copy evidence")
    from bdsp_roaming_header_copy_boundary import MEMCPY
    root=38422432
    row,=[w for w in report["candidates"] if w["root"]==root]
    code=nso.read(root,row["window_bytes"])
    if hashlib.sha256(code).hexdigest()!=row["sha256"]:raise ValueError("full import hash drift")
    if {c["site"] for c in row["calls"] if c["target"]==MEMCPY and any(a["owner"]=="UnsafeUtility" and a["name"]=="MemCpy" for a in c["aliases"])}!={38422528,38422600}:
        raise ValueError("full import copy identities drift")
    ops={i["site"]:(i["operation"],i["operands"]) for i in row["instructions"]}
    required={38422448:("mov","x20, x2"),38422452:("mov","x19, x0"),
        38422468:("mov","x21, x1"),38422484:("ldr","x8, [x19, #0x18]"),
        38422516:("mov","w2, #0x148"),38422520:("mov","x1, x21")}
    if any(ops.get(k)!=v for k,v in required.items()):raise ValueError("full import anchors drift")
    windows={root:code}
    cases=[]
    # Separate payloads, including independent perturbations of each
    # of the eight header bytes and all sixteen calc bytes.
    for seed in SEEDS:
        for mutation in (-1,*range(24)):
            obj=bytearray(fixture(seed))
            payload=bytearray((i*37+seed)&255 for i in range(CORE_SIZE+CALC_SIZE))
            struct.pack_into("<I",payload,0,seed)
            if mutation>=0:
                offset=mutation if mutation<8 else CORE_SIZE+mutation-8
                payload[offset]^=255
            obj[D:D+len(payload)]=payload
            obj[C+32:C+32+CORE_SIZE]=bytes(x^255 for x in payload[:CORE_SIZE])
            obj[K+32:K+32+CALC_SIZE]=bytes(x^255 for x in payload[CORE_SIZE:])
            b=bytes(obj)
            r,after=boundary(windows,38422484,38422528,b,
                extra={"x19":OBJ+A,"x20":OBJ+D+CORE_SIZE,"x21":OBJ+D})
            a=r["captured_registers"]
            if after!=b or tuple(a[k] for k in ("x0","x1","x2"))!=(OBJ+C+32,OBJ+D,CORE_SIZE):
                raise ValueError("full reverse core arguments")
            copied=host_copy(after,a)
            # Skip only the intervening assertion call. Capture preserved
            # registers at the call boundary rather than inventing new ones.
            saved={k:a[k] for k in ("x19","x20","x21")}
            q,after=boundary(windows,38422532,38422552,copied,extra=saved)
            if after!=copied:raise ValueError("full reverse calc assertion approach wrote memory")
            live={k:q["captured_registers"][k] for k in ("x19","x20","x21")}
            q,after=boundary(windows,38422556,38422600,copied,extra=live)
            a=q["captured_registers"]
            if after!=copied or tuple(a[k] for k in ("x0","x1","x2"))!=(OBJ+K+32,OBJ+D+CORE_SIZE,CALC_SIZE):
                raise ValueError(f"full reverse calc arguments: {a}")
            restored=host_copy(after,a)
            want=bytearray(b)
            want[C+32:C+32+CORE_SIZE]=payload[:CORE_SIZE]
            want[K+32:K+32+CALC_SIZE]=payload[CORE_SIZE:]
            if restored!=bytes(want):raise ValueError("full reverse payload mismatch")
            cases.append(dict(seed=seed,mutation=mutation,core_bytes=328,calc_bytes=16,
                header_hex=restored[C+32:C+40].hex(),other_bytes_preserved=True))
    return dict(schema="BDSP.RoamingFullImportFragments.V1",cases=cases,matched=len(cases),
        local_executions=3*len(cases),external_memcpy_execution_verified=False,
        full_runtime_deserializer_verified=False,actual_save_verified=False,
        original_instructions=row["instructions"])

def primitive_windows(nso,raw,meta,reg,modules):
    entries,images,skipped=cross_image_entries(nso,raw,meta,modules)
    if skipped or len(images)!=45:raise ValueError("module coverage")
    roots={CHECK:"CalcChecksum",ENCODE:"Encode",DECODE:"Decode"}
    rows=inspect(nso,entries,roots,limit=2048)
    for row in rows:
        a,=[a for a in row["aliases"] if a["owner"]=="Encoder" and a["namespace"]=="Pml.PokePara" and a["name"]==roots[row["root"]]]
        s=signature(raw,a)
        s["return_type"]=describe_type(nso,raw,meta,reg,s["return_type_index"])
        for p in s["parameters"]:p["type"]=describe_type(nso,raw,meta,reg,p["type_index"])
        row["signature"]=s
    children={c["target"] for w in rows for c in w["calls"] if c["aliases"] and c["target"] not in roots}
    if len(children)>32:raise ValueError("primitive child budget")
    allrows=rows+(inspect(nso,entries,children,limit=2048) if children else [])
    code={}
    for row in allrows:
        data=nso.read(row["root"],row["window_bytes"])
        if hashlib.sha256(data).hexdigest()!=row["sha256"]:raise ValueError("primitive hash drift")
        code[row["root"]]=data
    return code,allrows

def checksum_return(raw_w0,kind):
    """Interpret the registered UInt16 result, retaining raw W0 separately."""
    if kind!=7 or type(raw_w0) is not int or not 0<=raw_w0<=0xffffffff:
        raise ValueError("unsupported checksum return ABI")
    return raw_w0&0xffff

def verify_primitive_differential(report):
    expected={(root,seed,length) for root in (CHECK,ENCODE,DECODE)
        for seed in SEEDS for length in (2,16,320)}
    cases=report["cases"]
    if (not report["signature_supported"] or len(cases)!=len(expected)
        or {(c["root"],c["seed"],c["length"]) for c in cases}!=expected
        or not all(c["matched"] and c["status"]=="returned"
            and c["actual_sha256"]==c["expected_sha256"] for c in cases)
        or tuple(report[k] for k in ("checksum_matches","encode_matches","decode_matches"))!=(15,15,15)):
        raise ValueError("native codec differential incomplete or mismatched")
    for c in cases:
        if c["root"]==CHECK and (c["interpreted_return"]!=c["expected_return"]
            or checksum_return(c["actual_return"],7)!=c["interpreted_return"]):
            raise ValueError("checksum ABI evidence mismatch")
    return True

def primitives(code,rows):
    # Require the expected static signature before trying these registers.
    by={r["root"]:r["signature"] for r in rows if "signature" in r}
    def sig(root,kinds):
        s=by[root]
        return s["is_static"] and [p["type"]["kind"] for p in s["parameters"]]==kinds
    if (not sig(CHECK,[15,9]) or by[CHECK]["return_type"]["kind"]!=7
        or by[CHECK]["return_type"]["byref"]
        or not all(sig(r,[15,9,9]) and by[r]["return_type"]["kind"]==1
            and not by[r]["return_type"]["byref"] for r in (ENCODE,DECODE))):
        return dict(signature_supported=False,cases=[],checksum_matches=0,encode_matches=0,decode_matches=0)
    cases=[]
    for seed in SEEDS:
        for length in (2,16,320):
            data=bytes((i*29+seed)&255 for i in range(length))
            obj=bytes([0xa5])*64+data+bytes([0x5a])*64
            enc=crypt(data,seed)
            encrypted=obj[:64]+enc+obj[64+length:]
            for root,source,wanted,ret in ((CHECK,obj,obj,checksum(data)),(ENCODE,obj,encrypted,None),(DECODE,encrypted,obj,None)):
                r,after=execute(code,root,source,(OBJ+64,length,seed if root!=CHECK else 0),instruction_budget=32768)
                interpreted=checksum_return(r["return_u32"],by[CHECK]["return_type"]["kind"]) if root==CHECK else None
                matched=r["status"]=="returned" and after==wanted and (ret is None or interpreted==ret)
                cases.append(dict(root=root,seed=seed,length=length,status=r["status"],last_rva=r["last_rva"],
                    matched=matched,actual_sha256=hashlib.sha256(after).hexdigest(),expected_sha256=hashlib.sha256(wanted).hexdigest(),
                    actual_return=r["return_u32"],interpreted_return=interpreted,expected_return=ret))
    return dict(signature_supported=True,cases=cases,checksum_matches=sum(c["matched"] for c in cases if c["root"]==CHECK),
        encode_matches=sum(c["matched"] for c in cases if c["root"]==ENCODE),
        decode_matches=sum(c["matched"] for c in cases if c["root"]==DECODE))

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("fields","modules","candidates","boundary","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    nso=NSO(load(None));nso.dynamic();raw,_=fetch("metadata");meta=bind(raw)
    reg,=read(a.fields)["field_offset_candidates"]
    cases=copy_cases(nso,read(a.candidates),read(a.boundary))
    code,rows=primitive_windows(nso,raw,meta,reg,read(a.modules))
    result=dict(schema="BDSP.RoamingCodecFragments.V1",copy_cases=cases,copy_matches=len(cases),
        primitive_differential=primitives(code,rows),primitive_windows=rows,
        external_memcpy_execution_verified=False,full_runtime_serializer_verified=False,
        actual_save_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(result,sort_keys=True),flush=True)
    verify_primitive_differential(result["primitive_differential"])
if __name__=="__main__":main()
