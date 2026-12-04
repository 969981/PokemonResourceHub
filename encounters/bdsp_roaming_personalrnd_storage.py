"""Bounded original PersonalRnd storage/roaming producer composition.

All buffers are synthetic. Decoder, encoder, checksum, allocator and live
runtime are not executed; this is not a complete Pokemon storage codec.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,execute
from bdsp_roaming_seed_bridge import load_window
from bdsp_roaming_seed_consumer import CANONICAL,MASK64

CORE=33859216
GET=38422640
SET=38438304
SAVE=32541536
C,A,H,R=0x80,0x180,0x280,0x380
HEADER=H+32

def fixture(pointer=True,length=2):
    b=bytearray([0xa5])*0x500
    struct.pack_into("<Q",b,C+32,OBJ+A)
    struct.pack_into("<Q",b,A+24,OBJ+H if pointer else 0)
    struct.pack_into("<I",b,H+24,length)
    struct.pack_into("<I",b,R+24,2)
    return bytes(b)

def boundary(windows,entry,end,obj,regs=(0,0,0),extra=None,capture=(),expected=None):
    r,after=execute(windows,entry,obj,regs,extra_registers=extra,
        stop_before=end,capture_registers=capture)
    if r["status"]!="reached_boundary" or r["boundary_rva"]!=end:
        raise ValueError(f"accessor boundary failed {entry}: {r['status']} / {r['last_rva']}")
    if after!=(obj if expected is None else expected):
        raise ValueError(f"unexpected memory change at {entry}")
    return r,after

def verify_anchors(rows):
    by={w["root"]:w for w in rows}
    required={
        CORE:{33859216:("ldr","x0, [x0, #0x20]"),33859220:("mov","x1, xzr"),33859224:("b","#0x24a4870")},
        GET:{38422692:("ldr","x8, [x19, #0x18]"),38422700:("ldr","w9, [x8, #0x18]"),
             38422704:("add","x8, x8, #0x20"),38422712:("csel","x19, xzr, x8, eq"),
             38422752:("ldr","w0, [x19]")},
        SET:{38438328:("mov","w20, w1"),38438364:("ldr","x8, [x19, #0x18]"),
             38438372:("ldr","w9, [x8, #0x18]"),38438376:("add","x8, x8, #0x20"),
             38438384:("csel","x21, xzr, x8, eq"),38438400:("bl","#0x24a42f0"),
             38438436:("str","w20, [x21]"),38438456:("b","#0x24a3f20")}}
    for root,anchors in required.items():
        ops={i["site"]:(i["operation"],i["operands"]) for i in by[root]["instructions"]}
        if any(ops.get(k)!=v for k,v in anchors.items()):raise ValueError(f"accessor anchor drift {root}")
    return by

def replay(windows):
    guards=[]
    for pointer,length in ((False,0),(True,0),(True,1),(True,2)):
        obj=fixture(pointer,length)
        want=OBJ+HEADER if pointer and length else 0
        for start,end,reg in ((38422692,38422724,"x19"),(38438364,38438396,"x21")):
            r,_=boundary(windows,start,end,obj,extra={"x19":OBJ+A},capture=(reg,))
            if r["captured_registers"][reg]!=want:raise ValueError("array selection mismatch")
            guards.append(dict(entry=start,pointer_present=pointer,length=length,selected=bool(want)))
    cases=[]
    for seed in CANONICAL:
        for slot in (0,1):
            obj=fixture()
            # Exercise the original W1 copy, then the post-check store.
            v,_=boundary(windows,38438328,38438332,obj,regs=(OBJ+A,seed,0),capture=("x20",))
            p,_=boundary(windows,38438364,38438396,obj,extra={"x19":OBJ+A},capture=("x21",))
            if p["captured_registers"]["x21"]!=OBJ+HEADER or v["captured_registers"]["x20"]!=seed:
                raise ValueError("setter live-in mismatch")
            expected=bytearray(obj);struct.pack_into("<I",expected,HEADER,seed)
            _,stored=boundary(windows,38438436,38438440,obj,
                extra={"x20":v["captured_registers"]["x20"],"x21":p["captured_registers"]["x21"]},expected=bytes(expected))
            core,_=boundary(windows,CORE,GET,stored,regs=(OBJ+C,123,0),capture=("x0","x1"))
            if core["captured_registers"]!={"x0":OBJ+A,"x1":0}:raise ValueError("CoreParam getter forwarding mismatch")
            q,_=boundary(windows,38422692,38422724,stored,extra={"x19":core["captured_registers"]["x0"]},capture=("x19",))
            if q["captured_registers"]["x19"]!=OBJ+HEADER:raise ValueError("getter pointer mismatch")
            value,_=boundary(windows,38422752,38422756,stored,extra={"x19":q["captured_registers"]["x19"]},capture=("x0",))
            got=value["captured_registers"]["x0"]
            if got!=seed:raise ValueError("getter seed mismatch")
            off=R+36+32*slot
            expected=bytearray(stored);struct.pack_into("<Q",expected,off,seed)
            _,saved=boundary(windows,32541704,32541732,stored,regs=(got,0,0),
                extra={"x23":OBJ+R,"x21":slot},expected=bytes(expected))
            cases.append(dict(seed=seed,slot=slot,header_value=got,stored_seed=struct.unpack_from("<Q",saved,off)[0],
                other_bytes_preserved=True))
    return cases,guards

def audit(nso,producer,consumer,save):
    if (producer["valid_store_count"]!=14 or producer["guard_count"]!=14
        or consumer["canonical_matches"]!=18 or consumer["diagnostic_matches"]!=14
        or consumer["native_initialization_matches"]!=32):
        raise ValueError("prior evidence incomplete")
    sig=producer["signatures"]
    if (sig[str(CORE)]["return_type"]["kind"]!=9 or sig[str(GET)]["return_type"]["kind"]!=9
        or sig[str(SET)]["parameters"][0]["type"]["kind"]!=9):raise ValueError("UInt32 identity drift")
    rows=verify_anchors(producer["accessor_windows"])
    windows={}
    for root,row in rows.items():
        code=nso.read(root,row["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=row["sha256"]:raise ValueError("accessor hash drift")
        windows[root]=code
    row,=[w for w in save["windows"] if w["rva"]==SAVE]
    windows[SAVE],_=load_window(nso,row)
    cases,guards=replay(windows)
    if len(cases)!=18 or len(guards)!=8:raise ValueError("coverage drift")
    return dict(schema="BDSP.RoamingPersonalRndStorage.V1",cases=cases,array_selection_cases=guards,
        matched=len(cases),array_selection_matches=len(guards),local_executions=7*len(cases)+len(guards),
        accessor_header_data_offset=0,storage_width=4,producer_record_offset=4,
        consumer_fixed_uint32_verified=True,local_storage_roundtrip_verified=True,
        encoder_execution_verified=False,full_runtime_verified=False,actual_save_verified=False,
        stored_seed_to_pkhex_ec_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("producer","consumer","save","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    nso=NSO(load(None));nso.dynamic()
    result=audit(nso,read(a.producer),read(a.consumer),read(a.save))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
