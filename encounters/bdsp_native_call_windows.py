"""Verify the Assembly-CSharp method table and inspect bounded ARM64 code windows."""
import argparse
from bisect import bisect_right
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import struct
from bdsp_nso_codegen import NSO,load
from bdsp_static_inventory import fetch
from bdsp_metadata_images import bind
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM

FOCUS={"EvCmdAddMovePoke","CheckMovePokeEnc","MovePoke_NextZone","GetLegendPokeEncountInfo","GetFieldEncountTableLegendPoke"}
MORE={"SetMovePokeData","GetMovePokeData","MovePoke_RandomZone","MovePoke_PlayerEqualZoneNextZone","FukkatuMvPoke","JumpMovePokeAffterBattle","SetEncountPokeLv","IsLegendPoke"}
def all_method_names(raw,meta):
    image,=[i for i in meta["images"] if i["name"]=="Assembly-CSharp.dll"]
    so,ss=struct.unpack_from("<II",raw,24)
    strings=raw[so:so+ss]
    def name(i):
        if not 0<=i<len(strings):
            raise ValueError("string bounds")
        end=strings.find(b"\0",i)
        if end<0:
            raise ValueError("unterminated name")
        return strings[i:end].decode("utf-8")
    to,ts=struct.unpack_from("<II",raw,160)
    mo,ms=struct.unpack_from("<II",raw,48)
    rows={}
    for ti in range(image["type_start"],image["type_start"]+image["type_count"]):
        p=to+ti*92
        tn,ns=map(name,struct.unpack_from("<II",raw,p))
        start=struct.unpack_from("<i",raw,p+40)[0]
        count=struct.unpack_from("<H",raw,p+68)[0]
        for mi in range(start,start+count):
            q=mo+mi*32
            ni,owner=struct.unpack_from("<Ii",raw,q)
            token=struct.unpack_from("<I",raw,q+20)[0]
            if owner!=ti or token>>24!=6 or not 0<=mi<ms//32:
                raise ValueError("method identity")
            rid=token&0xffffff
            if rid in rows:
                raise ValueError("duplicate RID")
            rows[rid]=dict(index=mi,token=token,name=name(ni),type_name=tn,namespace=ns)
    return rows

def inspect(nso,raw,meta,report):
    candidates=report["candidates"]
    if len(candidates)!=1:
        raise ValueError("expected unique prior module candidate")
    c=candidates[0]
    module=c["module_rva"]
    table=c["method_table_rva"]
    count=c["method_count"]
    names=all_method_names(raw,meta)
    if set(names)!=set(range(1,count+1)):
        raise ValueError("full metadata RID coverage differs from pointer table")
    if nso.u64(module+8)!=count or nso.ptr(module+16)!=table:
        raise ValueError("module layout mismatch")
    if nso.read(nso.ptr(module),len(b"Assembly-CSharp.dll\0"))!=b"Assembly-CSharp.dll\0":
        raise ValueError("module name mismatch")
    values=[nso.ptr(table+8*i) for i in range(count)]
    if any(v and not nso.in_text(v) for v in values):
        raise ValueError("non-executable pointer")
    # Find contiguous arrays of pointers to named module structures through RELA.
    # A module-array candidate is not claimed to be the actual code registration.
    refs=sorted(dst for dst,add in nso.reloc.items() if add==module)
    image_names={x["name"] for x in meta["images"]}
    def module_name(address):
        try:
            if address%8 or address==0:
                return None
            p=nso.ptr(address)
            for s in nso.segments[1:]:
                off=p-s["rva"]
                if 0<=off<s["size"]:
                    end=s["data"].find(b"\0",off,min(off+256,s["size"]))
                    if end>=0:
                        n=s["data"][off:end].decode("ascii")
                        if n in image_names:
                            return n
        except (ValueError,UnicodeError,struct.error):
            pass
        return None
    arrays=[]
    for ref in refs:
        entries={ref:"Assembly-CSharp.dll"}
        for direction in (-1,1):
            for i in range(1,len(image_names)+1):
                a=ref+direction*i*8
                try:
                    n=module_name(nso.ptr(a))
                except (ValueError,struct.error):
                    break
                if n is None or n in entries.values():
                    break
                entries[a]=n
        if len(entries)>1:
            arrays.append(dict(start=min(entries),count=len(entries),names=[entries[k] for k in sorted(entries)]))
    targets=defaultdict(list)
    for rid,v in enumerate(values,1):
        if v:
            targets[v].append(names[rid])
    starts=sorted(targets)
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    md.detail=False
    windows=[]
    for rid,v in enumerate(values,1):
        m=names[rid]
        if m["name"] not in FOCUS|MORE or not v:
            continue
        idx=bisect_right(starts,v)
        upper=starts[idx] if idx<len(starts) else nso.segments[0]["size"]+nso.segments[0]["rva"]
        # The next known method is an upper bound, not an exact function end.
        length=min(upper-v,4096)
        code=nso.read(v,length)
        insns=[]
        calls=[]
        for ins in md.disasm(code,v):
            insns.append(dict(rva=ins.address,mnemonic=ins.mnemonic,operands=ins.op_str))
            if ins.mnemonic=="bl" and ins.op_str.startswith("#"):
                target=int(ins.op_str[1:],0)
                calls.append(dict(site=ins.address,target=target,aliases=targets.get(target,[])))
        if not insns or insns[0]["rva"]!=v:
            raise ValueError("cannot disassemble entry")
        windows.append(dict(**m,rid=rid,rva=v,window_bytes=length,decoded_bytes=4*len(insns),
            sha256=hashlib.sha256(code).hexdigest(),entry_alias_count=len(targets[v]),instructions=insns,direct_calls=calls,
            boundary_verified=False))
    if not FOCUS.issubset({m["name"] for m in windows}):
        raise ValueError("focus method coverage")
    return dict(module_rva=module,method_table_rva=table,metadata_rids=len(names),
        nonnull_pointers=sum(bool(v) for v in values),unique_entry_rvas=len(starts),
        module_relative_refs=refs,module_array_candidates=arrays,windows=windows,
        runtime_verified=False,function_boundaries_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path)
    g.add_argument("--public-pinned",action="store_true")
    p.add_argument("--mapping",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root=a.source.resolve() if a.source else None
    out=a.output.resolve()
    hub=Path(__file__).resolve().parent.parent
    if out.exists() or any(r in (out,*out.parents) for r in (root,hub) if r is not None):
        raise ValueError("new output must be outside Hub and source")
    raw,src=fetch("metadata",root)
    nso=NSO(load(root))
    nso.dynamic()
    result=inspect(nso,raw,bind(raw),json.loads(a.mapping.read_text(encoding="utf-8")))
    result["metadata_source"]=src
    with out.open("x",encoding="utf-8") as f:
        json.dump(result,f)
    # Only summary and named direct-call candidates in CI logs, not code payload.
    print(json.dumps({k:v for k,v in result.items() if k!="windows"}|{
        "windows":[{k:v for k,v in m.items() if k not in ("instructions","direct_calls")}|
        {"direct_call_count":len(m["direct_calls"]),
        "named_calls":[x for x in m["direct_calls"] if x["aliases"]][:30]} for m in result["windows"]]},sort_keys=True),flush=True)
if __name__=="__main__":
    main()
