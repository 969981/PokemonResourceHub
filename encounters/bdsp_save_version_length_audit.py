"""Native version-length table lookup and metadata usage identity candidates.

No real version lengths are inferred from synthetic table values.
"""
import argparse
import json
from pathlib import Path
import struct
from collections import defaultdict
from bdsp_native_rng_replay import OBJ,execute
from bdsp_roaming_hash_index_audit import window,require
from bdsp_roaming_save_identity import names_at

SLOTS={"known_playerwork":0x4b79518,"version_table_class":0x4ba0398,"marshal_type_handle":0x4bbfcf8}
FAIL=0x2cebe74

def version_index(version,length):
    if not 37<=version<=0x7fffffff:return None
    i=version-37
    return i if i<length else None

def replay(nso,row):
    require(row,{47102628:("ldr","x8, [x0, #0xb8]"),
        47102632:("sub","x9, x20, #0x25"),47102636:("ldr","x8, [x8]"),
        47102640:("ldr","w10, [x8, #0x18]"),47102644:("cmp","w9, w10"),
        47102648:("b.hs","#0x2cebe74"),47102652:("add","x8, x8, x9, lsl #2"),
        47102656:("ldr","w23, [x8, #0x20]")})
    rows=[]
    for size in (0,1,2,4):
        for v in (37,38,39,40,41,42,0x7fffffff):
            obj=bytearray(768)
            # Synthetic class -> static fields -> Int32[].
            struct.pack_into("<Q",obj,0xb8,OBJ+0x100)
            struct.pack_into("<Q",obj,0x100,OBJ+0x180)
            struct.pack_into("<I",obj,0x198,size)
            for i in range(size):struct.pack_into("<I",obj,0x1a0+4*i,0x100000+i*0x1234)
            index=version_index(v,size)
            r,after=execute(window(nso,row),47102628,bytes(obj),(OBJ,0,0),
                extra_registers={"x20":v},stop_before=(47102660,FAIL),
                capture_registers=("x23",),capture_object_reads=True)
            boundary=47102660 if index is not None else FAIL
            if r["status"]!="reached_boundary" or r["boundary_rva"]!=boundary or after!=bytes(obj):
                raise ValueError("version size lookup boundary")
            if index is not None:
                expected=0x100000+index*0x1234
                if r["captured_registers"]["x23"]!=expected or not any(x["offset"]==0x1a0+4*index and x["width"]==4 for x in r["object_reads"]):
                    raise ValueError("version table lookup mismatch")
            rows.append(dict(version=v,synthetic_table_size=size,index=index,boundary=boundary,
                synthetic_length=r["captured_registers"]["x23"] if index is not None else None))
    return rows

def usage_candidates(nso,raw,reg,meta):
    """Try v24 metadata usage registration and independently pin known class."""
    slots={}
    for k,slot in SLOTS.items():
        try:slots[k]=dict(slot=slot,cell=nso.ptr(slot))
        except (ValueError,struct.error) as e:slots[k]=dict(slot=slot,error=str(e))
    result=dict(slots=slots,known_anchor_verified=False)
    try:
        addr=reg["field_count_rva"]+32
        count=nso.u64(addr);table=nso.ptr(addr+8)
        if not 0<count<=2000000:raise ValueError("usage registration count")
        nso.read(table,count*8)
        targets={s["cell"] for s in slots.values() if "cell" in s}
        matches=defaultdict(list)
        for i in range(count):
            ptr=nso.ptr(table+i*8)
            if ptr in targets:matches[ptr].append(i)
        off,size=struct.unpack_from("<II",raw,192)
        if size%8 or off+size>len(raw):raise ValueError("usage pair bounds")
        wanted={i for ids in matches.values() for i in ids}
        pairs=defaultdict(list)
        for dest,source in struct.iter_unpack("<II",raw[off:off+size]):
            if dest in wanted:pairs[dest].append(source)
        to,_=struct.unpack_from("<II",raw,160);name=names_at(raw)
        tp=reg["preceding_pairs"][-2]["pointer"];tc=reg["preceding_pairs"][-2]["count"]
        for s in slots.values():
            rows=[]
            for i in matches.get(s.get("cell"),[]):
                for source in sorted(set(pairs[i])):
                    tag=source>>29;typ=source&0x1fffffff
                    r=dict(usage_index=i,source=source,tag=tag,type_index=typ)
                    if tag in (1,2) and typ<tc:
                        try:
                            entry=nso.ptr(tp+8*typ)
                            data,bits=struct.unpack("<QI",nso.read(entry,12))
                            if (bits>>16)&255 in (0x11,0x12) and data<meta["type_count"]:
                                p=to+data*92
                                n,ns=map(name,struct.unpack_from("<II",raw,p))
                                r.update(definition_index=data,name=n,namespace=ns)
                        except (ValueError,struct.error):pass
                    rows.append(r)
            s["candidates"]=rows
        anchor=slots["known_playerwork"].get("candidates",[])
        result.update(usage_count=count,usage_table=table,
            known_anchor_verified=any(r.get("name")=="PlayerWork" and r.get("definition_index")==4178 for r in anchor))
    except (ValueError,struct.error) as e:result["error"]=str(e)
    return result

def type_inventory(nso,raw,meta,reg,usage):
    name=names_at(raw);to,_=struct.unpack_from("<II",raw,160);fo,fs=struct.unpack_from("<II",raw,96)
    ids={r["definition_index"] for s in usage["slots"].values() for r in s.get("candidates",[]) if "definition_index" in r}
    rows=[]
    for i in range(meta["type_count"]):
        p=to+i*92;n,ns=map(name,struct.unpack_from("<II",raw,p))
        if i not in ids and not ("save" in n.lower() and ("data" in n.lower() or "size" in n.lower())):continue
        sz=nso.ptr(reg["type_size_table"]+8*i)
        if not sz:continue
        sizes=list(struct.unpack("<IIII",nso.read(sz,16)))
        start=struct.unpack_from("<i",raw,p+36)[0];count=struct.unpack_from("<H",raw,p+72)[0]
        if count and not 0<=start<=fs//12-count:raise ValueError("type field bounds")
        fields=[]
        ptr=nso.ptr(reg["field_offset_table"]+i*8) if count else 0
        for j in range(count):
            ni,typ,tok=struct.unpack_from("<IiI",raw,fo+12*(start+j))
            off=struct.unpack("<i",nso.read(ptr+4*j,4))[0] if ptr else None
            fields.append(dict(name=name(ni),type_index=typ,token=tok,offset_candidate=off))
        rows.append(dict(definition_index=i,name=n,namespace=ns,size_words=sizes,fields=fields))
    return rows

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("identity","fields","output"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    nso=NSO(load(None));nso.dynamic()
    raw,_=fetch("metadata");meta=bind(raw)
    reg,=read(a.fields)["field_offset_candidates"]
    row,=[r for r in read(a.identity)["windows"] if r["root"]==47102464]
    cases=replay(nso,row);usage=usage_candidates(nso,raw,reg,meta)
    types=type_inventory(nso,raw,meta,reg,usage)
    result=dict(schema="BDSP.SaveVersionLengthAudit.V1",base_version=37,synthetic_lookup_cases=cases,
        usage=usage,type_candidates=types,real_version_lengths_verified=False,marshal_size_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(lookup_matches=len(cases),usage=usage,type_candidates=[
        dict(definition_index=t["definition_index"],name=t["name"],namespace=t["namespace"],size_words=t["size_words"],
        field_count=len(t["fields"])) for t in types],real_version_lengths_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":main()
