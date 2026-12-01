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
        # AAPCS64 outgoing argument slots are SP-relative. Track exact
        # widths and invalidate overlapping stores; never infer missing bytes.
        if m.startswith(("st","cas","swp")):
            s={k:v for k,v in s.items() if not k.startswith("stack:")}
            pair=m in ("stp","stnp") and len(ops)==3
            single=m in ("str","stur","strb","sturb","strh","sturh") and len(ops)==2
            if (pair or single) and ops[-1].type==ARM64_OP_MEM and not i.writeback:
                mem=ops[-1].mem
                if i.reg_name(mem.base)=="sp" and not mem.index:
                    stores=[]
                    for op in ops[:-1]:
                        if op.type!=ARM64_OP_REG:
                            break
                        n=i.reg_name(op.reg)
                        if not re.fullmatch(r"[wx][0-9]+|[wx]zr",n):
                            break
                        width=1 if m in ("strb","sturb") else 2 if m in ("strh","sturh") else 4 if n.startswith("w") else 8
                        stores.append((width,values(old,op,i)))
                    if len(stores)==len(ops)-1:
                        offset=mem.disp
                        total=sum(w for w,_ in stores)
                        for k,b in old.items():
                            if k.startswith("stack:"):
                                _,at,sz=k.split(":")
                                at,sz=int(at),int(sz)
                                if offset+total<=at or at+sz<=offset:
                                    s[k]=b
                        for width,v in stores:
                            if v is not None:
                                s[f"stack:{offset}:{width}"]=frozenset(x&((1<<(8*width))-1) for x in v)
                            offset+=width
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

PKHEX_REV="a5311f9f55a84376fd2e2499b25d9fb9640d9f2d"
PKHEX_BLOB="2b9ed426ff66cfb696d79514bef1b62b5324d824"
PKHEX_PATH="PKHeX.Core/Legality/Encounters/Data/Gen8/Encounters8b.cs"
def read_reference(raw):
    if hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=PKHEX_BLOB:
        raise ValueError("PKHeX pinned roaming source blob mismatch")
    rows=[]
    for line in raw.decode("utf-8-sig").splitlines():
        if "IsRoaming = true" not in line:
            continue
        match=re.search(r"new\(BDSP\)\s*\{\s*Species = (\d+), Level = (\d+), Location = (\d+), FlawlessIVCount = (\d+), IsRoaming = true\s*\}",line)
        if not match:
            raise ValueError("unexpected roaming reference declaration")
        species,level,location,iv=map(int,match.groups())
        rows.append(dict(species=species,level=level,location=location,flawless_iv_count=iv,roaming=True))
    if sorted(r["species"] for r in rows)!=[481,488]:
        raise ValueError("roaming reference coverage")
    return rows

def compare_reference(rows,reference):
    # Candidate evidence is not path-correlated or a complete native generator.
    reports=[]
    for row in rows:
        if row["method"] not in ("EvCmdAddMovePoke","FukkatuMvPoke"):
            continue
        for call in row["observations"]:
            if call["target"]!=CREATE:
                continue
            regs=call["register_candidates"]
            stack=call["stack_candidates"]
            slots={}
            for name,offset in (("seikaku1",0),("form0",8),("form1",16),("talentVNum",24)):
                slots[name]=[dict(key=k,values=v) for k,v in sorted(stack.items()) if int(k.split(":")[1])==offset]
            for ref in reference:
                # Do not cross-product independent candidate sets.
                species_match=ref["species"] in regs.get("x0",[])
                level_match=regs.get("x1")==[ref["level"]]
                reports.append(dict(method=row["method"],site=call["site"],reference=ref,
                    species_candidate_match=species_match,level_singleton_match=level_match,
                    sex_raw_candidates=regs.get("x5",[]),nature_raw_candidates=regs.get("x6",[]),
                    stack_argument_candidates=slots,location_native_verified=False,
                    path_correlation_verified=False,full_generator_verified=False))
    if len(reports)!=4:
        raise ValueError("roaming comparison call coverage")
    if not all(r["species_candidate_match"] and r["level_singleton_match"] for r in reports):
        raise ValueError("roaming native candidate/reference mismatch")
    return dict(reference_commit=PKHEX_REV,reference_blob=PKHEX_BLOB,comparisons=reports,
        reference_rows=len(reference),native_generation_verified=False)

def verify_raw_call_contract(rows,reference):
    """Require exact observed raw caller constants, not callee semantics."""
    expected_regs={"x0":[481,488],"x1":[50],"x2":[0],"x3":[1],"x4":[0],"x5":[255],"x6":[65535],"x7":[255]}
    expected_stack={"stack:0:2":[65535],"stack:8:2":[0],"stack:16:2":[0],"stack:24:1":[3]}
    expected_sites={"EvCmdAddMovePoke":46654380,"FukkatuMvPoke":32545780}
    checks=[]
    for method,site in expected_sites.items():
        row,=[r for r in rows if r["method"]==method]
        call,=[c for c in row["observations"] if c["target"]==CREATE]
        if call["site"]!=site or call["register_candidates"]!=expected_regs:
            raise ValueError("native roaming register contract drift: "+method)
        for key,val in expected_stack.items():
            if call["stack_candidates"].get(key)!=val:
                raise ValueError("native roaming stack contract drift: "+method+" "+key)
        for ref in reference:
            if ref["flawless_iv_count"]!=call["stack_candidates"]["stack:24:1"][0]:
                raise ValueError("reference IV count mismatch")
        checks.append(dict(method=method,site=site,raw_parameter_coverage=12,iv_argument_reference_match=True,
            sentinel_semantics_verified=False,iv_generation_verified=False))
    return checks

def main():
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path)
    g.add_argument("--public-pinned",action="store_true")
    p.add_argument("--windows",type=Path,required=True)
    p.add_argument("--output",type=Path)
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
    report=dict(native_constant_flow=rows,semantic_probability_verified=False)
    if a.public_pinned:
        from urllib.request import urlopen
        url=f"https://raw.githubusercontent.com/kwsch/PKHeX/{PKHEX_REV}/{PKHEX_PATH}"
        with urlopen(url,timeout=60) as response:
            raw=response.read()
        reference=read_reference(raw)
        report["roaming_core_v1"]=compare_reference(rows,reference)
        report["raw_call_contract"]=verify_raw_call_contract(rows,reference)
    if a.output:
        a.output.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":
    main()
