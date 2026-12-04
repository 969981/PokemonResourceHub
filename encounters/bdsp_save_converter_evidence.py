"""Native registered save converters: bounded direct edges and roaming copy replay."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,execute

SAVE_TO=1752896
SAVE_FROM=1756048
ENC_TO=1982576
ENC_FROM=1983136
ENC_CLEAN=1983776
EXPECTED={4180:(SAVE_TO,SAVE_FROM,1760416),5231:(ENC_TO,ENC_FROM,ENC_CLEAN)}
REF_BLOCK=588156

def pin(prior):
    matches=[t for t in prior["table_candidates"] if t["count"]==597 and t["unique_type_count"]==597]
    if len(matches)!=1:raise ValueError("interop table identity")
    table=matches[0]
    for ti,ptrs in EXPECTED.items():
        rows=[r for r in table["selected"] if any(a["definition_index"]==ti for a in r["type_aliases"])]
        if len(rows)!=1 or tuple(rows[0][k] for k in ("marshal_to_native","marshal_from_native","marshal_cleanup"))!=ptrs:
            raise ValueError("converter registration drift")
        hits=[r for r in prior["target_row_candidates"] if r["address"]==rows[0]["address"] and all(r["neighbor_shape_matches"])]
        if len(hits)!=1:raise ValueError("independent relocation evidence")
    return table

def decode(nso,start,end):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    if not 0<end-start<=16384:raise ValueError("window budget")
    data=nso.read(start,end-start)
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    ins=list(md.disasm(data,start))
    if not ins or ins[0].address!=start:raise ValueError("window decode")
    return data,ins

def row(i):return dict(site=i.address,operation=i.mnemonic,operands=i.op_str)

def approaches(ins,targets):
    """Recover simple block-local address expressions; unknowns stay unknown."""
    from capstone.arm64 import ARM64_OP_REG,ARM64_OP_IMM
    from bdsp_versioned_save_reference import canon
    starts={ins[0].address}
    for i in ins:
        m=i.mnemonic
        if m in ("b","br","ret","cbz","cbnz","tbz","tbnz") or m.startswith("b."):
            starts.add(i.address+4)
            if i.operands and i.operands[-1].type==ARM64_OP_IMM:starts.add(i.operands[-1].imm)
    state={};result=[]
    for i in ins:
        pc,m,ops=i.address,i.mnemonic,i.operands
        if pc in starts:state.clear()
        if m=="bl" and ops and ops[0].type==ARM64_OP_IMM:
            target=ops[0].imm
            if target in targets:
                result.append(row(i)|dict(target=target,argument_expressions={k:v for k,v in state.items() if k in ("x0","x1","x2","x3")},
                    preceding=[row(j) for j in ins if pc-64<=j.address<=pc]))
            state={k:v for k,v in state.items() if k in {"x"+str(a) for a in range(19,29)}}
            continue
        old=state.copy()
        _,writes=i.regs_access()
        for r in writes:state.pop(canon(i.reg_name(r)),None)
        if len(ops)<2 or ops[0].type!=ARM64_OP_REG:continue
        dst=i.reg_name(ops[0].reg);key=canon(dst)
        if m in ("mov","movz") and ops[1].type==ARM64_OP_IMM:
            state[key]=dict(constant=ops[1].imm<<ops[1].shift.value)
        elif m=="movk" and ops[1].type==ARM64_OP_IMM and "constant" in old.get(key,{}):
            shift=ops[1].shift.value
            state[key]=dict(constant=(old[key]["constant"]&~(0xffff<<shift))|(ops[1].imm<<shift))
        elif m=="mov" and dst.startswith("x") and ops[1].type==ARM64_OP_REG:
            src=canon(i.reg_name(ops[1].reg));state[key]=old.get(src,dict(base=src,offset=0))
        elif m=="add" and dst.startswith("x") and len(ops)==3 and ops[1].type==ARM64_OP_REG:
            src=canon(i.reg_name(ops[1].reg))
            a=old.get(src,dict(base=src,offset=0))
            b=dict(constant=ops[2].imm<<ops[2].shift.value) if ops[2].type==ARM64_OP_IMM else old.get(canon(i.reg_name(ops[2].reg)),{}) if ops[2].type==ARM64_OP_REG and not ops[2].shift.value else {}
            if "constant" in b:
                if "constant" in a:state[key]=dict(constant=a["constant"]+b["constant"])
                elif "base" in a:state[key]=dict(base=a["base"],offset=a["offset"]+b["constant"])
        if m in ("blr","br","ret"):state.clear()
    return result

def replay_first_record(nso,data,ins):
    # Original instructions already observed in successful CI. Execute only
    # the bounded non-null, length >= 2 first array-element copy.
    expected={1982784:("ldr","x8, [x20, #0x40]"),1982788:("cbz","x8, #0x1e417c"),
        1982792:("ldr","x9, [x8, #0x18]"),1982796:("cmp","x9, #2"),
        1982800:("b.lo","#0x1e41bc"),1982804:("ldp","x9, x10, [x8, #0x20]"),
        1982808:("add","x12, x19, #0x13c"),1982812:("ldp","x11, x8, [x8, #0x30]"),
        1982816:("stp","x11, x8, [x12, #0x10]"),1982820:("stp","x9, x10, [x12]")}
    by={i.address:(i.mnemonic,i.op_str) for i in ins}
    if any(by.get(pc)!=v for pc,v in expected.items()):raise ValueError("native record copy anchor drift")
    out=[]
    for seed in (0,1,73,255):
        buf=bytearray([0xa5])*2048
        source=0x100;dest=0x400;array=0x200
        struct.pack_into("<Q",buf,source+0x40,OBJ+array)
        struct.pack_into("<Q",buf,array+0x18,2)
        record=bytes((seed+i*17)&255 for i in range(32))
        buf[array+0x20:array+0x40]=record
        expected=bytearray(buf);expected[dest+0x13c:dest+0x15c]=record
        r,after=execute({ENC_TO:data},1982784,bytes(buf),(0,0,0),
            extra_registers={"x19":OBJ+dest,"x20":OBJ+source},stop_before=1982824)
        if r["status"]!="reached_boundary" or after!=bytes(expected):raise ValueError("first record native copy mismatch")
        out.append(dict(seed=seed,source_array_offset=32,destination_offset=316,width=32))
    return out

def audit(nso,prior):
    table=pin(prior)
    # Adjacent registered converter entries bound the windows, not exact ends.
    ranges=((SAVE_TO,SAVE_FROM),(SAVE_FROM,1760416),(ENC_TO,ENC_FROM),(ENC_FROM,ENC_CLEAN))
    windows=[];replay=[]
    for start,end in ranges:
        data,ins=decode(nso,start,end)
        hits=approaches(ins,{ENC_TO,ENC_FROM,ENC_CLEAN})
        windows.append(dict(root=start,upper_bound=end,sha256=hashlib.sha256(data).hexdigest(),
            instructions=[row(i) for i in ins],encounter_calls=hits,function_boundary_verified=False))
        if start==ENC_TO:replay=replay_first_record(nso,data,ins)
    return dict(schema="BDSP.SaveConverterEvidence.V1",table=table["table"],first_record_replays=replay,
        windows=windows,reference_encounter_offset=REF_BLOCK,native_disk_offsets_verified=False,
        actual_save_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--interop",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();nso=NSO(load(None));nso.dynamic()
    result=audit(nso,json.loads(a.interop.read_text()))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(first_record_replays=result["first_record_replays"],
        converter_windows=[{k:v for k,v in w.items() if k!="instructions"}|
            {"record_copy_tail":[i for i in w["instructions"] if 1982824<=i["site"]<1982896] if w["root"]==ENC_TO else []} for w in result["windows"]],
        native_disk_offsets_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":main()
