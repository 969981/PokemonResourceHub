"""Recover verified native call signatures and block-local ARM64 immediate definitions."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import struct
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_REG,ARM64_OP_IMM
from bdsp_nso_codegen import NSO,load
from bdsp_static_inventory import fetch,metadata_inventory
from bdsp_metadata_images import bind
from bdsp_native_call_windows import all_method_names

TARGETS={"EvCmdAddMovePoke","FukkatuMvPoke","CheckMovePokeEnc","MovePoke_NextZone","SetEncountPokeLv"}
CALLEES={"CreateSimpleParty","GetWork","RandomValue","RandomRange","get_Item","SetMovePokeData","SetMovePokeData_Status","MovePoke_RandomZone"}
def signature(raw,method):
    info=metadata_inventory(raw)
    strings=raw[info["string_offset"]:info["string_offset"]+info["string_bytes"]]
    def name(idx):
        if not 0<=idx<len(strings):
            raise ValueError("string bounds")
        end=strings.find(b"\0",idx)
        if end<0:
            raise ValueError("unterminated name")
        return strings[idx:end].decode("utf-8")
    mo,ms=struct.unpack_from("<II",raw,48)
    po,ps=struct.unpack_from("<II",raw,88)
    mi=method["index"]
    if not 0<=mi<ms//32:
        raise ValueError("method bounds")
    p=mo+mi*32
    ni,owner,ret,first=struct.unpack_from("<Iiii",raw,p)
    token,flags,iflags,slot,argc=struct.unpack_from("<IHHHH",raw,p+20)
    if token!=method["token"] or name(ni)!=method["name"] or (argc and not 0<=first<=ps//12-argc):
        raise ValueError("signature identity")
    params=[]
    for i in range(argc):
        ni,tok,typ=struct.unpack_from("<IIi",raw,po+12*(first+i))
        params.append(dict(ordinal=i,name=name(ni),type_index=typ,token=tok))
    return dict(**method,is_static=bool(flags&16),return_type_index=ret,parameters=params)
def canonical(r):
    if re.fullmatch(r"[wx][0-9]+",r):
        return "x"+r[1:]
    return r

def audit(nso,raw,meta,mapping,windows):
    module,=mapping["candidates"]
    names=all_method_names(raw,meta)
    count=module["method_count"]
    if set(names)!=set(range(1,count+1)):
        raise ValueError("method RID coverage")
    by_rva=defaultdict(list)
    for rid,m in names.items():
        v=nso.ptr(module["method_table_rva"]+8*(rid-1))
        if v:
            by_rva[v].append(m)
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    md.detail=True
    result=[]
    for w in windows["windows"]:
        if w["name"] not in TARGETS:
            continue
        start=w["rva"]
        code=nso.read(start,w["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=w["sha256"]:
            raise ValueError("native window identity")
        ins=list(md.disasm(code,start))
        entries={start}
        for i in ins:
            m=i.mnemonic
            if m in ("b","br","ret","cbz","cbnz","tbz","tbnz") or m.startswith("b."):
                entries.add(i.address+4)
                if i.operands and i.operands[-1].type==ARM64_OP_IMM:
                    entries.add(i.operands[-1].imm)
        state={}
        observations=[]
        immediate_sites=[]
        conversions=[]
        for i in ins:
            pc,m,ops=i.address,i.mnemonic,i.operands
            if pc in entries:
                state.clear()
            if m=="bl" and ops and ops[0].type==ARM64_OP_IMM:
                target=ops[0].imm
                callee=[x for x in by_rva[target] if x["name"] in CALLEES]
                if callee:
                    observations.append(dict(site=pc,target=target,signatures=[signature(raw,x) for x in callee],
                        constants={k:v for k,v in state.items() if k in {"x"+str(i) for i in range(8)}},
                        scope="same_basic_block_only"))
                # Calls invalidate caller-saved registers; preserve only proven callee-saved integer constants.
                state={k:v for k,v in state.items() if re.fullmatch(r"x(19|2[0-8])",k)}
                continue
            old=state.copy()
            try:
                _,writes=i.regs_access()
                for r in writes:
                    state.pop(canonical(i.reg_name(r)),None)
            except Exception:
                state.clear()
                continue
            if m in ("fmov","fcvtzs","fcvtzu","scvtf","ucvtf","fcmp"):
                conversions.append(dict(site=pc,operation=m,registers=[i.reg_name(o.reg) for o in ops if o.type==ARM64_OP_REG]))
            if len(ops)>=2 and ops[0].type==ARM64_OP_REG:
                dest=i.reg_name(ops[0].reg)
                k=canonical(dest)
                width=32 if dest.startswith("w") else 64
                mask=(1<<width)-1
                v=None
                if re.fullmatch(r"[wx][0-9]+",dest):
                    if m in ("mov","movz","movn","movk") and ops[1].type==ARM64_OP_IMM:
                        shift=ops[1].shift.value
                        imm=ops[1].imm<<shift
                        if m=="movn":
                            v=~imm
                        elif m=="movk":
                            if k in old:
                                v=(old[k]["value"]&~(0xffff<<shift))|imm
                        else:
                            v=imm
                        immediate_sites.append(dict(site=pc,register=dest,value=imm,operation=m))
                    elif m=="mov" and ops[1].type==ARM64_OP_REG:
                        src=i.reg_name(ops[1].reg)
                        if src in ("wzr","xzr"):
                            v=0
                        elif canonical(src) in old:
                            v=old[canonical(src)]["value"]
                    if v is not None:
                        state[k]=dict(value=v&mask,register=dest,site=pc)
            if m in ("b","br","blr","ret","cbz","cbnz","tbz","tbnz") or m.startswith("b."):
                state.clear()
        result.append(dict(method=w["name"],rva=start,call_observations=observations,conversions=conversions,
            immediate_sites=immediate_sites,full_dataflow_verified=False))
    if len(result)!=5:
        raise ValueError("focus window coverage")
    return result
def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path)
    g.add_argument("--public-pinned",action="store_true")
    p.add_argument("--mapping",type=Path,required=True)
    p.add_argument("--windows",type=Path,required=True)
    a=p.parse_args()
    root=a.source.resolve() if a.source else None
    raw,_=fetch("metadata",root)
    nso=NSO(load(root))
    nso.dynamic()
    result=audit(nso,raw,bind(raw),json.loads(a.mapping.read_text(encoding="utf-8")),json.loads(a.windows.read_text(encoding="utf-8")))
    print(json.dumps(dict(native_signature_audit=result,full_dataflow_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":
    main()
