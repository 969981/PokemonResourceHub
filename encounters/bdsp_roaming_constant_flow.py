"""Conservative bounded ARM64 constant propagation for roaming creation calls.

A finite set of constants is a may-value abstraction. Missing key means unknown,
not zero. Merge drops any fact missing on any incoming path. No branch feasibility
or correlation between registers is claimed; indirect exits remain unresolved.
"""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path
import re
import struct

MAX_VALUES=8
FOCUS={"EvCmdAddMovePoke","FukkatuMvPoke","CheckMovePokeEnc","MovePoke_NextZone"}
CREATE=46377280
CALL_TARGETS={CREATE,26840240,24988272,26866704,32541536,32542992,32543344,32543728}
def reg(name):
    return "x"+name[1:] if re.fullmatch(r"[wx][0-9]+",name) else name

def merge(a,b):
    out={}
    for k in a.keys()&b.keys():
        v=a[k]|b[k]
        if len(v)<=MAX_VALUES:
            out[k]=v
    return out

def solve(ins,start):
    from capstone.arm64 import ARM64_OP_REG,ARM64_OP_IMM,ARM64_OP_MEM
    bypc={i.address:i for i in ins}
    states={start:{}}
    queue=deque([start])
    iterations=0
    incomplete=False
    def values(state,op,i):
        if op.type==ARM64_OP_IMM:
            return frozenset([op.imm<<op.shift.value])
        if op.type==ARM64_OP_REG:
            n=i.reg_name(op.reg)
            if n in ("wzr","xzr"):
                return frozenset([0])
            v=state.get(reg(n))
            if v is not None and n.startswith("w"):
                return frozenset(x&0xffffffff for x in v)
            return v
        return None
    def transform(v,fn):
        if v is not None:
            return frozenset(fn(x) for x in v)
    def transfer(i,old):
        nonlocal incomplete
        s=old.copy()
        m,ops=i.mnemonic,i.operands
        if m in ("bl","blr"):
            # A callee may modify memory. No stack facts carried across calls.
            return {k:v for k,v in s.items() if re.fullmatch(r"x(19|2[0-8])",k)}
        try:
            _,writes=i.regs_access()
            for r in writes:
                k=reg(i.reg_name(r))
                s.pop(k,None)
                if k in ("sp","wsp"):
                    s={a:b for a,b in s.items() if not a.startswith("stack:")}
        except Exception:
            incomplete=True
            return {}
        # Stack facts are keyed by current SP-relative offset. Invalidate on
        # every unmodelled memory write or change of SP, including paired stores.
        if m.startswith(("st","cas","swp")):
            s={k:v for k,v in s.items() if not k.startswith("stack:")}
            if m in ("str","stur") and len(ops)==2 and ops[1].type==ARM64_OP_MEM and not i.writeback:
                mem=ops[1].mem
                if i.reg_name(mem.base)=="sp" and not mem.index and ops[0].type==ARM64_OP_REG:
                    n=i.reg_name(ops[0].reg)
                    if re.fullmatch(r"[wx][0-9]+|[wx]zr",n):
                        v=values(old,ops[0],i)
                        # Retain earlier disjoint aligned slots for plain stack stores.
                        width=4 if n.startswith("w") else 8
                        offset=mem.disp
                        for k,b in old.items():
                            if k.startswith("stack:"):
                                _,at,sz=k.split(":")
                                at,sz=int(at),int(sz)
                                if offset+width<=at or at+sz<=offset:
                                    s[k]=b
                        if v is not None:
                            s[f"stack:{offset}:{width}"]=v
            return s
        if len(ops)<2 or ops[0].type!=ARM64_OP_REG:
            return s
        dest=i.reg_name(ops[0].reg)
        if not re.fullmatch(r"[wx][0-9]+",dest):
            return s
        key=reg(dest)
        width=32 if dest.startswith("w") else 64
        mask=(1<<width)-1
        v=None
        if m in ("mov","movz"):
            v=values(old,ops[1],i)
        elif m=="movn":
            v=transform(values(old,ops[1],i),lambda x:~x)
        elif m=="movk" and ops[1].type==ARM64_OP_IMM:
            shift=ops[1].shift.value
            v=transform(old.get(key),lambda x:(x&~(0xffff<<shift))|(ops[1].imm<<shift))
        elif m in ("csel","csinc","csinv","csneg") and len(ops)>=3:
            a=values(old,ops[1],i)
            b=values(old,ops[2],i)
            if a is not None and b is not None:
                fn={"csel":lambda x:x,"csinc":lambda x:x+1,"csinv":lambda x:~x,"csneg":lambda x:-x}[m]
                v=a|transform(b,fn)
        elif m in ("add","sub","and","orr","eor") and len(ops)==3:
            a=values(old,ops[1],i)
            b=values(old,ops[2],i)
            # Shifted/extended register operands require further modelling.
            if a is not None and b is not None and ops[2].type==ARM64_OP_IMM:
                fn={"add":lambda x,y:x+y,"sub":lambda x,y:x-y,"and":lambda x,y:x&y,"orr":lambda x,y:x|y,"eor":lambda x,y:x^y}[m]
                v=frozenset(fn(x,y) for x in a for y in b)
        if v is not None and len(v)<=MAX_VALUES:
            s[key]=frozenset(x&mask for x in v)
        return s
    def successors(i):
        m=i.mnemonic
        if m in ("ret","br","eret","brk"):
            return []
        if m=="b" or m.startswith("b.") or m in ("cbz","cbnz","tbz","tbnz"):
            if not i.operands or i.operands[-1].type!=ARM64_OP_IMM:
                return []
            target=i.operands[-1].imm
            return [target] if m=="b" else [target,i.address+4]
        return [i.address+4]
    while queue:
        pc=queue.popleft()
        iterations+=1
        if iterations>50000:
            raise ValueError("constant propagation convergence limit")
        result=transfer(bypc[pc],states[pc])
        for nxt in successors(bypc[pc]):
            if nxt not in bypc:
                continue
            joined=merge(states[nxt],result) if nxt in states else result
            if nxt not in states or joined!=states[nxt]:
                states[nxt]=joined
                queue.append(nxt)
    observations=[]
    for pc,i in bypc.items():
        if pc not in states or i.mnemonic!="bl" or not i.operands or i.operands[0].type!=ARM64_OP_IMM:
            continue
        target=i.operands[0].imm
        if target not in CALL_TARGETS:
            continue
        s=states[pc]
        observations.append(dict(site=pc,target=target,register_candidates={k:sorted(v) for k,v in s.items() if re.fullmatch(r"x[0-7]",k)},
            stack_candidates={k:sorted(v) for k,v in s.items() if k.startswith("stack:")}))
    return dict(reachable_instructions=len(states),iterations=iterations,observations=observations,
        unsupported_register_access=incomplete,correlation_verified=False,complete_function_verified=False)

def main():
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path)
    g.add_argument("--public-pinned",action="store_true")
    p.add_argument("--windows",type=Path,required=True)
    a=p.parse_args()
    nso=NSO(load(a.source.resolve() if a.source else None))
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    md.detail=True
    rows=[]
    for w in json.loads(a.windows.read_text(encoding="utf-8"))["windows"]:
        if w["name"] not in FOCUS:
            continue
        code=nso.read(w["rva"],w["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=w["sha256"]:
            raise ValueError("window source mismatch")
        ins=list(md.disasm(code,w["rva"]))
        if len(ins)*4!=len(code):
            raise ValueError("incomplete disassembly")
        rows.append(dict(method=w["name"],rva=w["rva"],**solve(ins,w["rva"])))
    if len(rows)!=4:
        raise ValueError("focus coverage")
    print(json.dumps(dict(native_constant_flow=rows,semantic_probability_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":
    main()
