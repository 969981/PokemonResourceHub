"""Resolve InitializeArray's FieldInfo usage and literal data, without writing saves.

The metadata default-data bytes are accepted only with an exact field identity,
64-byte registered backing type, and the original array initialization anchors.
"""
import argparse
import json
from pathlib import Path
import struct
import hashlib
from bdsp_roaming_save_identity import names_at,cross_image_entries,inspect
from bdsp_native_rng_replay import OBJ,execute

FIELD_SLOT=0x4ba0390
CCTOR=28481040
SIZE_COUNT=16
BASE_VERSION=37
INDEX_STORES={24762976:(24761616,24762960,9),24764428:(24761616,24764424,22),
              24787996:(24786208,24787992,22)}

def decode_table(data):
    if len(data)!=64:raise ValueError("version table must be 64 bytes")
    values=struct.unpack("<16I",data)
    if any(x<0xe9828 or x>16*1024*1024 for x in values):
        raise ValueError("implausible size entry")
    return [dict(version=BASE_VERSION+i,length=v) for i,v in enumerate(values)]

def metadata_field(raw,ti,ordinal):
    name=names_at(raw)
    to,ts=struct.unpack_from("<II",raw,160);fo,fs=struct.unpack_from("<II",raw,96)
    if not 0<=ti<ts//92:raise ValueError("type definition")
    p=to+ti*92;n,ns=map(name,struct.unpack_from("<II",raw,p))
    start=struct.unpack_from("<i",raw,p+36)[0];count=struct.unpack_from("<H",raw,p+72)[0]
    if not 0<=ordinal<count or not 0<=start+ordinal<fs//12:raise ValueError("field ordinal")
    fi=start+ordinal;ni,typ,tok=struct.unpack_from("<IiI",raw,fo+fi*12)
    return dict(owner=n,namespace=ns,definition_index=ti,field_index=fi,ordinal=ordinal,
                name=name(ni),type_index=typ,token=tok)

def default_bytes(raw,fi,n):
    off,size=struct.unpack_from("<II",raw,64)
    data,ds=struct.unpack_from("<II",raw,72)
    rows={(t,i) for f,t,i in struct.iter_unpack("<iii",raw[off:off+size]) if f==fi}
    if len(rows)!=1:raise ValueError("unique field default missing")
    t,i=rows.pop()
    if not 0<=i<=ds-n:raise ValueError("default data bounds")
    return raw[data+i:data+i+n],dict(default_type_index=t,data_index=i)

def resolve_field_usage(nso,raw,reg):
    cell=nso.ptr(FIELD_SLOT)
    count=nso.u64(reg["field_count_rva"]+32)
    table=nso.ptr(reg["field_count_rva"]+40)
    ids={i for i in range(count) if nso.ptr(table+8*i)==cell}
    off,size=struct.unpack_from("<II",raw,192)
    sources={(d,s) for d,s in struct.iter_unpack("<II",raw[off:off+size]) if d in ids}
    if len(sources)!=1:raise ValueError("unique FieldInfo usage missing")
    uid,source=sources.pop()
    tag=source>>29;index=source&0x1fffffff
    if tag!=4:raise ValueError("usage is not FieldInfo")
    off,size=struct.unpack_from("<II",raw,200)
    if size%8 or index>=size//8:raise ValueError("field reference bounds")
    typ,ordinal=struct.unpack_from("<ii",raw,off+8*index)
    tp=reg["preceding_pairs"][-2]["pointer"];tc=reg["preceding_pairs"][-2]["count"]
    if not 0<=typ<tc:raise ValueError("owner type index")
    address=nso.ptr(tp+8*typ);ti,bits=struct.unpack("<QI",nso.read(address,12))
    if (bits>>16)&255 not in (0x11,0x12):raise ValueError("field owner kind")
    field=metadata_field(raw,ti,ordinal)
    if not 0<=field["type_index"]<tc:raise ValueError("backing type index")
    ptr=nso.ptr(tp+8*field["type_index"])
    definition,flags=struct.unpack("<QI",nso.read(ptr,12))
    if (flags>>16)&255!=0x11:raise ValueError("backing value type")
    sz=nso.ptr(reg["type_size_table"]+8*definition)
    sizes=list(struct.unpack("<IIII",nso.read(sz,16)))
    if sizes[1]!=64:raise ValueError("backing native size")
    payload,default=default_bytes(raw,field["field_index"],64)
    return dict(slot=FIELD_SLOT,cell=cell,usage_index=uid,source=source,field_reference_index=index,
                field=field,backing_definition=definition,backing_sizes=sizes,default=default,
                data_sha256=hashlib.sha256(payload).hexdigest(),values=decode_table(payload))

def constants(raw,fields):
    out=[]
    for f in fields:
        if not f["is_static"] or not f["attributes"]&0x40 or f["kind"]!=8:continue
        field=metadata_field_by_token(raw,f["token"])
        data,src=default_bytes(raw,field["field_index"],4)
        out.append(dict(name=f["name"],value=struct.unpack("<i",data)[0],token=f["token"],default=src))
    return out

def metadata_field_by_token(raw,token):
    to,_=struct.unpack_from("<II",raw,160)
    start=struct.unpack_from("<i",raw,to+4180*92+36)[0]
    count=struct.unpack_from("<H",raw,to+4180*92+72)[0]
    fo,_=struct.unpack_from("<II",raw,96)
    ordinals=[i for i in range(count) if struct.unpack_from("<I",raw,fo+(start+i)*12+8)[0]==token]
    ordinal,=ordinals
    return metadata_field(raw,4180,ordinal)

def verify_initializer(init):
    ops={i["site"]:(i["operation"],i["operands"]) for i in init["instructions"]}
    expected={28481100:("mov","w1, #0x10"),28481108:("adrp","x8, #0x4ba0000"),
              28481112:("ldr","x8, [x8, #0x390]"),28481116:("ldr","x1, [x8]"),
              28481128:("bl","#0x22c4ce0"),28481148:("str","x19, [x0]")}
    if any(ops.get(pc)!=op for pc,op in expected.items()):raise ValueError("initializer anchor drift")
    if not any(c["site"]==28481128 and any(a["name"]=="InitializeArray" for a in c["aliases"]) for c in init["calls"]):
        raise ValueError("InitializeArray identity")

def index_replay(nso,entries):
    rows={w["root"]:w for w in inspect(nso,entries,{x[0] for x in INDEX_STORES.values()}|{47146992})}
    result=[]
    for site,(root,start,register) in INDEX_STORES.items():
        row=rows[root];ops={i["site"]:(i["operation"],i["operands"]) for i in row["instructions"]}
        if ops.get(site)!=("str",f"w{register}, [x8, #0x84]") or ops.get(start)!=("ldr","x8, [x0, #0xb8]"):
            raise ValueError("index write anchor drift")
        code=nso.read(root,row["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=row["sha256"]:raise ValueError("window identity")
        for value in ((0xffffffff,) if register==9 else (0,1,2,0xffffffff)):
            obj=bytearray([0xa5])*512
            struct.pack_into("<Q",obj,0xb8,OBJ+0x100)
            expected=bytearray(obj);struct.pack_into("<I",expected,0x184,value)
            extra={"x22":value} if register==22 else {}
            r,after=execute({root:code},start,bytes(obj),(OBJ,0,0),extra_registers=extra,stop_before=site+4)
            if r["status"]!="reached_boundary" or after!=bytes(expected):raise ValueError("index write replay")
            result.append(dict(site=site,value=value,field_offset=0x84,synthetic_class=True))
    candidates=[]
    for row in rows.values():
        for site in [x for x in row["field84_accesses"] if x["operation"]=="str"]:
            reg=site["operands"].split(",")[0]
            aliases={reg,"x"+reg[1:]}
            defs=[i for i in row["instructions"] if i["site"]<site["site"] and
                i["operands"].split(",")[0] in aliases and not i["operation"].startswith(("str","stp","cmp","tst","cb","tb"))]
            candidates.append(dict(root=row["root"],site=site,preceding_register_definitions=defs[-12:],
                                  cfg_verified=False))
    return dict(cases=result,source_candidates=candidates,complete_lifecycle_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("initializer","fields","modules","output"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();read=lambda p:json.loads(p.read_text())
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    reg,=read(a.fields)["field_offset_candidates"]
    prior=read(a.initializer);verify_initializer(prior["initializer"])
    literal=constants(raw,prior["fields"])
    try:table=resolve_field_usage(nso,raw,reg);table_verified=True
    except (ValueError,struct.error) as e:table=dict(error=str(e));table_verified=False
    entries,modules,skipped=cross_image_entries(nso,raw,meta,read(a.modules))
    if skipped or len(modules)!=45:raise ValueError("module coverage")
    indexes=index_replay(nso,entries)
    result=dict(schema="BDSP.SaveBinarySizeAudit.V1",literal_constants=literal,
        binary_size=table,static_initializer_data_verified=table_verified,indexes=indexes,
        actual_save_verified=False,marshal_runtime_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
