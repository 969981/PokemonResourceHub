"""Resolve PlayerWork static field candidates and cross-image save call targets.

Registered offsets and native windows are static evidence, not a live class
pointer identity or a recovered serialization algorithm.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
from collections import defaultdict
from bdsp_roaming_setter_bounds import SAVE_ROOTS

def names_at(raw):
    so,ss=struct.unpack_from("<II",raw,24)
    strings=raw[so:so+ss]
    def name(i):
        if not 0<=i<len(strings):raise ValueError("string index")
        end=strings.find(b"\0",i)
        if end<0:raise ValueError("string terminator")
        return strings[i:end].decode("utf-8")
    return name

def field_candidates(nso,raw,meta,reg):
    name=names_at(raw)
    to,ts=struct.unpack_from("<II",raw,160);fo,fs=struct.unpack_from("<II",raw,96)
    if ts!=meta["type_count"]*92 or fs%12:raise ValueError("metadata layout")
    table=reg["preceding_pairs"][-2]["pointer"];nt=reg["preceding_pairs"][-2]["count"]
    image,=[i for i in meta["images"] if i["name"]=="Assembly-CSharp.dll"]
    rows=[]
    for ti in range(image["type_start"],image["type_start"]+image["type_count"]):
        p=to+92*ti
        tn,ns=map(name,struct.unpack_from("<II",raw,p))
        if tn!="PlayerWork":continue
        first=struct.unpack_from("<i",raw,p+36)[0];count=struct.unpack_from("<H",raw,p+72)[0]
        if not 0<=first<=fs//12-count:raise ValueError("PlayerWork fields")
        ptr=nso.ptr(reg["field_offset_table"]+ti*8)
        for j in range(count):
            ni,typ,tok=struct.unpack_from("<IiI",raw,fo+12*(first+j))
            if not 0<=typ<nt:raise ValueError("field type index")
            entry=nso.ptr(table+8*typ)
            data,bits=struct.unpack("<QI",nso.read(entry,12))
            off=struct.unpack("<i",nso.read(ptr+j*4,4))[0]
            rows.append(dict(owner_definition=ti,owner=tn,namespace=ns,name=name(ni),
                type_index=typ,token=tok,offset=off,kind=(bits>>16)&255,
                attributes=bits&0xffff,is_static=bool(bits&0x10)))
    if not rows:raise ValueError("PlayerWork metadata missing")
    return rows

def static_slot(rows):
    return [r for r in rows if r["is_static"] and r["offset"]==0x84]

def method_names(raw,image):
    name=names_at(raw)
    to,_=struct.unpack_from("<II",raw,160);mo,ms=struct.unpack_from("<II",raw,48)
    out={}
    for ti in range(image["type_start"],image["type_start"]+image["type_count"]):
        p=to+92*ti;tn,ns=map(name,struct.unpack_from("<II",raw,p))
        start=struct.unpack_from("<i",raw,p+40)[0];count=struct.unpack_from("<H",raw,p+68)[0]
        if count and not 0<=start<=ms//32-count:raise ValueError("method range")
        for j in range(start,start+count):
            ni,owner=struct.unpack_from("<Ii",raw,mo+j*32)
            token=struct.unpack_from("<I",raw,mo+j*32+20)[0]
            if owner!=ti or token>>24!=6:raise ValueError("method identity")
            rid=token&0xffffff
            if rid in out:raise ValueError("duplicate RID")
            out[rid]=dict(image=image["name"],name=name(ni),owner=tn,namespace=ns,index=j,token=token)
    return out

def cross_image_entries(nso,raw,meta,prior):
    arrays=prior["module_array_candidates"]
    a,=[a for a in arrays if a["count"]==45 and "Assembly-CSharp.dll" in a["names"]]
    by_name={i["name"]:i for i in meta["images"]}
    entries=defaultdict(list);modules=[];skipped=[]
    for j,n in enumerate(a["names"]):
        try:
            module=nso.ptr(a["start"]+8*j)
            if nso.read(nso.ptr(module),len(n)+1)!=n.encode()+b"\0":raise ValueError("module identity")
            count=nso.u64(module+8);table=nso.ptr(module+16)
            names=method_names(raw,by_name[n])
            if set(names)!=set(range(1,count+1)):raise ValueError("method RID coverage")
            if count:nso.read(table,count*8)
            values=[nso.ptr(table+8*(rid-1)) for rid in names]
            if any(v and not nso.in_text(v) for v in values):raise ValueError("nontext pointer")
            for v,m in zip(values,names.values()):
                if v:entries[v].append(m)
            modules.append(dict(image=n,module=module,count=count,nonnull=sum(bool(v) for v in values)))
        except (ValueError,struct.error) as exc:
            skipped.append(dict(image=n,error=str(exc)))
    if not any(m["image"]=="Assembly-CSharp.dll" for m in modules):raise ValueError("game module missing")
    return entries,modules,skipped

def field_operand(operand):
    # Stack accesses are not object fields.
    return bool(re.search(r"\[x\d+, #0x84\]",operand))

def inspect(nso,entries,roots,limit=8192):
    from bisect import bisect_right
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    starts=sorted(entries);rows=[]
    for root in sorted(set(roots)):
        if root not in entries:raise ValueError("root missing")
        i=bisect_right(starts,root)
        size=min(limit,starts[i]-root) if i<len(starts) else min(limit,nso.segments[0]["rva"]+nso.segments[0]["size"]-root)
        code=nso.read(root,size)
        ins=[];calls=[];indirect=[];fields=[]
        for x in md.disasm(code,root):
            r=dict(site=x.address,operation=x.mnemonic,operands=x.op_str)
            ins.append(r)
            if x.mnemonic in ("bl","b") and x.op_str.startswith("#0x"):
                target=int(x.op_str[1:],16)
                if x.mnemonic=="bl" or not root<=target<root+size:
                    calls.append(r|dict(target=target,aliases=entries.get(target,[])))
            elif x.mnemonic in ("blr","br"):indirect.append(r)
            if x.mnemonic.startswith(("ldr","str","ldur","stur")) and field_operand(x.op_str):
                fields.append(r)
        rows.append(dict(root=root,aliases=entries[root],window_bytes=size,sha256=hashlib.sha256(code).hexdigest(),
            instructions=ins,calls=calls,indirect=indirect,field84_accesses=fields,function_boundary_verified=False))
    return rows

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("fields","modules","output"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    reg,=read(a.fields)["field_offset_candidates"]
    fields=field_candidates(nso,raw,meta,reg)
    entries,modules,skipped=cross_image_entries(nso,raw,meta,read(a.modules))
    field_roots=[pc for pc,ms in entries.items() if any(m["owner"]=="PlayerWork" and re.search(r"MovePoke|MovePokemon",m["name"],re.I) for m in ms)]
    roots=set(SAVE_ROOTS)|set(field_roots)|{47141728}
    windows=inspect(nso,entries,roots)
    hash_roots=[47103984,47102464]
    hash_callees={c["target"] for w in windows if w["root"] in hash_roots for c in w["calls"] if c["aliases"]}
    children=inspect(nso,entries,hash_callees) if hash_callees else []
    result=dict(schema="BDSP.RoamingSaveIdentity.V1",playerwork_fields=fields,
        static_field84_candidates=static_slot(fields),modules=modules,skipped_modules=skipped,
        windows=windows,hash_callee_windows=children,live_static_class_verified=False,
        hash_algorithm_verified=False,disk_serialization_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(field84_candidates=static_slot(fields),playerwork_field_count=len(fields),
        module_count=len(modules),skipped_modules=skipped,field_access_windows=[
            dict(root=w["root"],aliases=w["aliases"],accesses=w["field84_accesses"]) for w in windows if w["field84_accesses"]],
        hash_windows=[dict(root=w["root"],aliases=w["aliases"],instructions=w["instructions"],calls=w["calls"],indirect=w["indirect"]) for w in windows if w["root"] in hash_roots],
        hash_callee_count=len(children),hash_algorithm_verified=False),sort_keys=True),flush=True)

if __name__=="__main__":main()
