"""Bind verified v24.2+ method definitions to owning IL2CPP image and type identities."""
import argparse
import json
from pathlib import Path
import struct
from bdsp_static_inventory import fetch,metadata_inventory
from bdsp_metadata_methods import parse

def bind(raw):
    result=parse(raw)
    if result["layout"]!="24.2+":
        raise ValueError("unsupported image layout")
    info=metadata_inventory(raw)
    strings=raw[info["string_offset"]:info["string_offset"]+info["string_bytes"]]
    def name(idx):
        if not 0<=idx<len(strings):
            raise ValueError("name bounds")
        end=strings.find(b"\0",idx)
        if end<0:
            raise ValueError("unterminated name")
        return strings[idx:end].decode("utf-8")
    io,size=struct.unpack_from("<II",raw,168)
    if io<32 or size%40 or io+size>len(raw):
        raise ValueError("image table bounds")
    nt=result["type_count"]
    owners=[None]*nt
    images=[]
    for index in range(size//40):
        pos=io+index*40
        ni,assembly,start,count,exstart,excount,entry,token,attrstart,attrcount=struct.unpack_from("<IiiIiIiIiI",raw,pos)
        image=name(ni)
        if not image or token!=1 or (count and not 0<=start<=nt-count):
            raise ValueError("image definition invalid")
        images.append(dict(index=index,name=image,assembly_index=assembly,type_start=start,type_count=count))
        for ti in range(start,start+count):
            if owners[ti] is not None:
                raise ValueError("overlapping image owner")
            owners[ti]=index
    if any(o is None for o in owners):
        raise ValueError("unowned type definition")
    to,tsize=struct.unpack_from("<II",raw,160)
    if tsize!=nt*92:
        raise ValueError("type stride mismatch")
    byval={}
    for ti in range(nt):
        p=to+ti*92
        ni,nsi,byval_index=struct.unpack_from("<IIi",raw,p)
        if byval_index<0:
            continue
        v=dict(type_index=ti,name=name(ni),namespace=name(nsi),image=images[owners[ti]]["name"])
        byval.setdefault(byval_index,[]).append(v)
    keys=set()
    for m in result["methods"]:
        img=images[owners[m["declaring_type_index"]]]
        m["image"]=img["name"]
        m["image_index"]=img["index"]
        m["method_rid"]=m["token"]&0xffffff
        key=(img["index"],m["token"])
        if key in keys or not m["method_rid"]:
            raise ValueError("duplicate/invalid method token in image")
        keys.add(key)
        m["return_type_candidates"]=byval.get(m["return_type_index"],[])
        for param in m["parameters"]:
            param["type_candidates"]=byval.get(param["type_index"],[])
    return dict(images=images,methods=result["methods"],type_count=nt,method_count=result["method_count"],
                runtime_verified=False,native_address_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path)
    g.add_argument("--public-pinned",action="store_true")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root=a.source.resolve() if a.source else None
    out=a.output.resolve()
    hub=Path(__file__).resolve().parent.parent
    if any(r in (out,*out.parents) for r in (root,hub) if r is not None):
        raise ValueError("output must be outside Hub/source")
    raw,src=fetch("metadata",root)
    result=bind(raw)
    result["source"]=src
    with out.open("x",encoding="utf-8") as f:
        json.dump(result,f)
    focus={"EvCmdAddMovePoke","CheckMovePokeEnc","MovePoke_NextZone","GetLegendPokeEncountInfo","GetFieldEncountTableLegendPoke"}
    print(json.dumps(dict(images=len(result["images"]),type_count=result["type_count"],method_count=result["method_count"],
        selected_methods=len(result["methods"]),focus=[m for m in result["methods"] if m["name"] in focus],
        native_address_verified=False),sort_keys=True),flush=True)

if __name__=="__main__":
    main()
