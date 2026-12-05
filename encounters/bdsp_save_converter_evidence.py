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

def checked_ops(ins,expected):
    by={i.address:(i.mnemonic,i.op_str) for i in ins}
    if any(by.get(pc)!=v for pc,v in expected.items()):
        raise ValueError("converter instruction anchor drift")

def absolute_offsets(block,relative,stride=32):
    if type(block) is not int or block<0 or stride!=32:
        raise ValueError("invalid block or stride")
    if tuple(relative)!=(316,348) or relative[-1]+stride>392:
        raise ValueError("invalid record layout")
    return [block+x for x in relative]

def stack_reservation(highest_store_offset,width=8):
    """Space above synthetic SP, excluding the 16-byte top margin."""
    if type(highest_store_offset) is not int or highest_store_offset<0 or width<=0:
        raise ValueError("invalid stack store extent")
    size=(highest_store_offset+width+15)//16*16
    if size>4096:raise ValueError("stack extent exceeds replay limit")
    return size

def parent_boundary(nso,data,ins,root):
    from bdsp_native_rng_replay import STACK,PAGE
    from bdsp_versioned_save_reference import reaching_defs
    if root==SAVE_TO:
        start,end,reg,entry_reg,definition=1754040,1754056,"x19","x1",1752932
        expected={1754040:("mov","w8, #0xf97c"),1754044:("movk","w8, #8, lsl #16"),
            1754048:("add","x1, x19, x8"),1754052:("stp","x10, x11, [sp, #0x48]"),
            1754056:("bl","#0x1e4070"),1752932:("mov","x19, x1")}
        arg="x1"
    elif root==SAVE_FROM:
        start,end,reg,entry_reg,definition=1757436,1757492,"x20","x0",1756120
        expected={1757436:("mov","w8, #0xf97c"),1757440:("movk","w8, #8, lsl #16"),
            1757448:("add","x0, x20, x8"),1757452:("add","x1, sp, #0x3c8"),
            1757492:("bl","#0x1e42a0"),1756120:("mov","x20, x0")}
        arg="x0"
    else:raise ValueError("unknown parent")
    checked_ops(ins,expected)
    defs=reaching_defs(ins,root,reg).get(end,frozenset())
    live=reaching_defs(ins,root,entry_reg).get(definition,frozenset())
    samples=[]
    # Reverse conversion writes through SP+0x410; reserve its full extent.
    reservation=stack_reservation(0x410 if root==SAVE_FROM else 0x48,16)
    for address in (OBJ,OBJ+0x100,0x200000000):
        obj=bytes([0xa5])*128
        r,after=execute({root:data},start,obj,(0,0,0),extra_registers={reg:address},
            stop_before=end,capture_registers=(arg,),entry_stack_bytes=reservation)
        if r["status"]!="reached_boundary" or after!=obj or r["captured_registers"][arg]!=address+REF_BLOCK:
            raise ValueError(f"parent encounter argument replay mismatch root={root} base={address:#x} reservation={reservation} status={r['status']} last={r['last_rva']} observed={r['captured_registers']} changed={r['changed_bytes']}")
        samples.append(dict(base=address,argument=r["captured_registers"][arg],offset=REF_BLOCK))
    return dict(root=root,callsite=end,base_register=reg,base_definitions=sorted(defs),
        entry_register_definitions=sorted(live),base_from_entry_verified=defs==frozenset({definition}) and live==frozenset({-1}),
        stack_reservation=reservation,argument_replays=samples)

def replay_pair(data,ins):
    checked_ops(ins,{1982784:("ldr","x8, [x20, #0x40]"),
        1982788:("cbz","x8, #0x1e417c"),1982792:("ldr","x9, [x8, #0x18]"),
        1982796:("cmp","x9, #2"),1982800:("b.lo","#0x1e41bc"),
        1982804:("ldp","x9, x10, [x8, #0x20]"),1982808:("add","x12, x19, #0x13c"),
        1982812:("ldp","x11, x8, [x8, #0x30]"),1982816:("stp","x11, x8, [x12, #0x10]"),
        1982820:("stp","x9, x10, [x12]"),1982824:("ldr","x8, [x20, #0x40]"),
        1982828:("ldp","x9, x10, [x8, #0x40]"),1982832:("ldp","x11, x8, [x8, #0x50]"),
        1982836:("stp","x11, x8, [x12, #0x30]"),1982840:("stp","x9, x10, [x12, #0x20]")})
    results=[]
    for seed in (0,1,73,255):
        for length in (2,3):
            obj=bytearray([0xa5])*2048
            source,array,dest=0x100,0x200,0x400
            struct.pack_into("<Q",obj,source+0x40,OBJ+array)
            struct.pack_into("<Q",obj,array+0x18,length)
            a=bytes((seed+i*17)&255 for i in range(32))
            b=bytes((seed+97+i*29)&255 for i in range(32))
            obj[array+0x20:array+0x60]=a+b
            expected=bytearray(obj);expected[dest+316:dest+380]=a+b
            r,after=execute({ENC_TO:data},1982784,bytes(obj),(0,0,0),
                extra_registers={"x19":OBJ+dest,"x20":OBJ+source},stop_before=1982844)
            if r["status"]!="reached_boundary" or r["boundary_rva"]!=1982844 or after!=bytes(expected):
                raise ValueError("dual record native copy mismatch")
            results.append(dict(seed=seed,array_length=length,relative_offsets=[316,348],width=32))
    guards=[]
    for length in (None,0,1):
        obj=bytearray([0xa5])*2048
        struct.pack_into("<Q",obj,0x140,0 if length is None else OBJ+0x200)
        if length is not None:struct.pack_into("<Q",obj,0x218,length)
        boundary=0x1e417c if length is None else 0x1e41bc
        r,after=execute({ENC_TO:data},1982784,bytes(obj),(0,0,0),
            extra_registers={"x19":OBJ+0x400,"x20":OBJ+0x100},stop_before=(0x1e417c,0x1e41bc,1982844))
        if r["status"]!="reached_boundary" or r["boundary_rva"]!=boundary or after!=bytes(obj):
            raise ValueError("array guard boundary mismatch")
        guards.append(dict(array_length=length,boundary=boundary,unchanged=True))
    return results,guards

def roundtrip_vectors():
    """Independent full-byte patterns and a mutation at each of 64 offsets."""
    baseline=bytes((i*19+7)&255 for i in range(64))
    yield "all_zero",bytes(64)
    yield "all_ff",bytes([255])*64
    yield "pattern",baseline
    yield "reversed",baseline[::-1]
    for i in range(64):
        b=bytearray(baseline);b[i]^=255
        yield f"byte_{i}",bytes(b)

def replay_bidirectional(to_data,to_ins,from_data,from_ins):
    # The reverse fragment assumes the original allocation/write barrier
    # already ran. Check the allocation count and pointer write anchors,
    # but do not emulate or claim proof of those external calls.
    checked_ops(from_ins,{1983364:("mov","w1, #2"),
        1983368:("bl","#0x2afb00"),1983372:("str","x0, [x19, #0x40]!"),
        1983384:("bl","#0x2afa20"),1983388:("add","x9, x20, #0x13c"),
        1983392:("ldr","x8, [x19]"),1983396:("ldp","x10, x11, [x9]"),
        1983400:("ldp","x12, x13, [x9, #0x10]"),
        1983404:("stp","x12, x13, [x8, #0x30]"),
        1983408:("stp","x10, x11, [x8, #0x20]"),
        1983412:("ldr","x8, [x19]"),1983416:("ldp","x10, x11, [x9, #0x20]"),
        1983420:("ldp","x12, x9, [x9, #0x30]"),
        1983424:("stp","x12, x9, [x8, #0x50]"),
        1983428:("stp","x10, x11, [x8, #0x40]")})
    checked_ops(to_ins,{1982784:("ldr","x8, [x20, #0x40]"),
        1982808:("add","x12, x19, #0x13c"),1982840:("stp","x9, x10, [x12, #0x20]")})
    results=[]
    source,arr,native,cell,target=0x100,0x200,0x400,0x700,0x800
    for label,payload in roundtrip_vectors():
        obj=bytearray([0xa5])*3072
        struct.pack_into("<Q",obj,source+0x40,OBJ+arr)
        struct.pack_into("<Q",obj,arr+0x18,2)
        struct.pack_into("<Q",obj,cell,OBJ+target)
        struct.pack_into("<Q",obj,target+0x18,2)
        obj[arr+0x20:arr+0x60]=payload
        # Use nonidentical destination bytes, even for the all-zero case.
        poison=bytes(b^255 for b in payload)
        obj[native+316:native+380]=poison
        obj[target+0x20:target+0x60]=poison
        expected=bytearray(obj);expected[native+316:native+380]=payload
        forward,encoded=execute({ENC_TO:to_data},1982784,bytes(obj),(0,0,0),
            extra_registers={"x19":OBJ+native,"x20":OBJ+source},stop_before=1982844)
        if forward["status"]!="reached_boundary" or forward["boundary_rva"]!=1982844 or encoded!=bytes(expected):
            raise ValueError(f"native forward roundtrip mismatch {label}: {forward['status']}")
        expected[target+0x20:target+0x60]=payload
        reverse,decoded=execute({ENC_FROM:from_data},1983388,encoded,(0,0,0),
            extra_registers={"x19":OBJ+cell,"x20":OBJ+native},stop_before=1983432)
        if reverse["status"]!="reached_boundary" or reverse["boundary_rva"]!=1983432 or decoded!=bytes(expected):
            raise ValueError(f"native reverse roundtrip mismatch {label}: {reverse['status']}")
        # Verify the reverse fragment independently of the forward result:
        # start from a different native payload and a separately poisoned array.
        independent=bytearray(obj)
        independent[native+316:native+380]=poison
        independent[target+0x20:target+0x60]=payload
        reverse_only,actual=execute({ENC_FROM:from_data},1983388,bytes(independent),(0,0,0),
            extra_registers={"x19":OBJ+cell,"x20":OBJ+native},stop_before=1983432)
        independent[target+0x20:target+0x60]=poison
        if reverse_only["status"]!="reached_boundary" or reverse_only["boundary_rva"]!=1983432 or actual!=bytes(independent):
            raise ValueError(f"native independent reverse mismatch {label}: {reverse_only['status']}")
        results.append(dict(vector=label,byte_count=64,forward=True,reverse=True,
            independent_reverse=True,other_bytes_preserved=True))
    return dict(cases=results,vector_count=len(results),instruction_replay_count=3*len(results),
        forward_range=[1982784,1982840],reverse_range=[1983388,1983428],
        array_header_bytes=32,record_offsets=[316,348],record_size=32,
        unknown_bytes_per_record=[21,22,23,29,30,31],
        allocation_execution_verified=False,full_converter_execution_verified=False)

def audit(nso,prior):
    table=pin(prior)
    # Adjacent registered converter entries bound the windows, not exact ends.
    ranges=((SAVE_TO,SAVE_FROM),(SAVE_FROM,1760416),(ENC_TO,ENC_FROM),(ENC_FROM,ENC_CLEAN))
    windows=[];replay=[];parent=[];pair=[];guards=[];converter_data={}
    for start,end in ranges:
        data,ins=decode(nso,start,end)
        if start in (ENC_TO,ENC_FROM):converter_data[start]=(data,ins)
        hits=approaches(ins,{ENC_TO,ENC_FROM,ENC_CLEAN})
        windows.append(dict(root=start,upper_bound=end,sha256=hashlib.sha256(data).hexdigest(),
            instructions=[row(i) for i in ins],encounter_calls=hits,function_boundary_verified=False))
        if start in (SAVE_TO,SAVE_FROM):parent.append(parent_boundary(nso,data,ins,start))
        if start==ENC_TO:
            replay=replay_first_record(nso,data,ins)
            pair,guards=replay_pair(data,ins)
    bidirectional=replay_bidirectional(*converter_data[ENC_TO],*converter_data[ENC_FROM])
    return dict(schema="BDSP.SaveConverterEvidence.V1",bidirectional_replay=bidirectional,table=table["table"],first_record_replays=replay,
        windows=windows,reference_encounter_offset=REF_BLOCK,
        parent_boundaries=parent,dual_record_replays=pair,array_guard_replays=guards,
        composed_native_offsets=absolute_offsets(REF_BLOCK,(316,348)),
        native_serialized_layout_supported=all(p["base_from_entry_verified"] for p in parent),
        native_disk_offsets_verified=False,
        actual_save_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--interop",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();nso=NSO(load(None));nso.dynamic()
    result=audit(nso,json.loads(a.interop.read_text()))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(first_record_replays=result["first_record_replays"],
        parent_boundaries=result["parent_boundaries"],dual_record_replays=result["dual_record_replays"],
        bidirectional_replay=result["bidirectional_replay"],
        array_guard_replays=result["array_guard_replays"],composed_native_offsets=result["composed_native_offsets"],
        native_serialized_layout_supported=result["native_serialized_layout_supported"],
        converter_windows=[{k:v for k,v in w.items() if k!="instructions"}|
            {"record_copy_tail":[i for i in w["instructions"] if 1982824<=i["site"]<1982896] if w["root"]==ENC_TO else [],
             "reverse_converter_instructions":w["instructions"] if w["root"]==ENC_FROM else []} for w in result["windows"]],
        native_disk_offsets_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":main()
