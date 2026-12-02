"""Seeded IV + ability-index subregion differential, not full Pokemon generation."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,BOUNDED,execute,checked_windows
from bdsp_native_seeded_rng import NativeSeededRng
from bdsp_native_iv_replay import FIX,START,SPEC,ARRAY,WRAPPER,INNER,generate_iv,live_ins

END=33898356
ABILITY_START=33898252
ABILITY_VALUES=(0,1,2,253,254,255)

def ability_index(rng,value):
    if not 0<=value<=255:raise ValueError("ability index must be uint8")
    if value==254:return rng.get_rand(3),[3]
    if value==255:return rng.get_rand(2),[2]
    return value,[]

def reference(seed,count,initial_iv,ability):
    rng=NativeSeededRng(seed)
    iv=generate_iv(rng,count,initial_iv)
    index,bounds=ability_index(rng,ability)
    return dict(iv=iv["iv"],ability=index,bounds=iv["draw_bounds"]+bounds,
        state=[rng.s0,rng.s1],duplicate_draws=iv["duplicate_draws"])

def verify_ability_sites(code):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    from capstone.arm64 import ARM64_OP_IMM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    ins={i.address:i for i in md.disasm(code,FIX)}
    # Validate exact observed sentinel compares, branch and bounds before execution.
    for site,operation,value in ((33897936,"cmp",254),(33897952,"mov",3),
        (33898256,"cmp",254),(33898264,"cmp",255),(33898280,"mov",2)):
        i=ins[site]
        if i.mnemonic!=operation or i.operands[-1].type!=ARM64_OP_IMM or i.operands[-1].imm!=value:
            raise ValueError("ability immediate anchor drift")
    if ins[33898288].mnemonic!="bl" or ins[33898288].operands[0].imm!=BOUNDED:
        raise ValueError("ability RNG callsite drift")
    if ins[33898352].mnemonic!="strb" or ins[33898352].operands[-1].mem.disp!=68:
        raise ValueError("ability field write drift")
    return [dict(site=i.address,operation=i.mnemonic,operands=i.op_str)
        for i in ins.values() if 33897932<=i.address<END]

def replay(windows,live):
    rows=[]
    for seed in (0,1,2,3,0x12345678,0xffffffffffffffff,0x1020304050607080,0x87654321):
      for count in (0,1,3,5):
       for ability in ABILITY_VALUES:
        for initial_iv in ([-1]*6,[31,5,-1,17,-1,31]):
            ref=reference(seed,count,initial_iv,ability)
            rng=NativeSeededRng(seed)
            obj=bytearray(512)
            struct.pack_into("<Q",obj,SPEC+72,OBJ+ARRAY)
            struct.pack_into("<B",obj,SPEC+84,count)
            struct.pack_into("<B",obj,SPEC+68,ability)
            struct.pack_into("<I",obj,ARRAY+24,6)
            struct.pack_into("<6h",obj,ARRAY+32,*initial_iv)
            struct.pack_into("<Q",obj,WRAPPER+16,OBJ+INNER)
            struct.pack_into("<QQ",obj,INNER+32,rng.s0,rng.s1)
            r,after=execute(windows,START,bytes(obj),(0,0,0),extra_registers=live,
                stop_before=END,trace_sites=(BOUNDED,33897476))
            actual_iv=list(struct.unpack_from("<6h",after,ARRAY+32))
            actual_state=list(struct.unpack_from("<QQ",after,INNER+32))
            actual_ability=after[SPEC+68]
            bounds=[x["x1"]&0xffffffff for x in r["selected_trace"] if x["site"]==BOUNDED]
            successful=sum(x["site"]==33897476 for x in r["selected_trace"])
            ok=(r["status"]=="reached_boundary" and actual_iv==ref["iv"]
                and actual_state==ref["state"] and actual_ability==ref["ability"]
                and bounds==ref["bounds"] and successful==count)
            rows.append(dict(seed=hex(seed),count=count,input_ability=ability,initial_iv=initial_iv,
                actual_iv=actual_iv,expected_iv=ref["iv"],actual_ability=actual_ability,expected_ability=ref["ability"],
                actual_bounds=bounds,expected_bounds=ref["bounds"],actual_state=list(map(hex,actual_state)),
                expected_state=list(map(hex,ref["state"])),successful_selections=successful,
                status=r["status"],last_rva=r["last_rva"],matched=ok))
    return rows

def main():
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rng",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path);g.add_argument("--public-pinned",action="store_true")
    a=p.parse_args()
    nso=NSO(load(a.source.resolve() if a.source else None))
    report=json.loads(a.rng.read_text(encoding="utf-8"))
    windows=checked_windows(nso,report)
    iv=report["iv_region"]
    code=nso.read(FIX,iv["window_bytes"])
    if hashlib.sha256(code).hexdigest()!=iv["sha256"]:raise ValueError("FixInitSpec identity drift")
    windows[FIX]=code
    live,live_evidence=live_ins(code)
    ability_evidence=verify_ability_sites(code)
    rows=replay(windows,live)
    result=dict(samples=rows,expected=384,matched=sum(r["matched"] for r in rows),
        ability_counts={str(v):sum(r["matched"] for r in rows if r["input_ability"]==v) for v in ABILITY_VALUES},
        live_in_evidence=live_evidence,ability_evidence=ability_evidence,
        full_generator_verified=False,ability_species_mapping_verified=False,unseeded_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ("samples","live_in_evidence","ability_evidence")}|
        {"failures":[r for r in rows if not r["matched"]][:8]},sort_keys=True),flush=True)
    if result["matched"]!=384:raise ValueError("native IV/ability differential not accepted")
if __name__=="__main__":main()
