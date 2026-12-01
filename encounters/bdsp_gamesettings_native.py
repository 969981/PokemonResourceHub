"""Strict TypeTree-driven BDSP gamesettings extraction; no PKL inference."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from bdsp_unity_locator import HERE,unpack
from bdsp_underground_native import serialized,object_reader
from bdsp_masterdata_inventory import read_input,verify_source,object_name

TARGETS=("FieldEncountTable_d","FieldEncountTable_p","MapInfo","GameSettings","MapAttributeTable")
# Additional Unity common type strings not expanded by the existing v21 parser.
ALIASES={76:"bool",117:"double",231:"long long",789:"short",800:"SInt16",807:"SInt32",
         821:"SInt8",894:"TypelessData",907:"UInt16",914:"UInt32",921:"UInt64",
         934:"unsigned int",947:"unsigned long long",966:"unsigned short"}
FORMATS={"bool":"B","char":"B","UInt8":"B","SInt8":"b","short":"h","SInt16":"h",
         "UInt16":"H","unsigned short":"H","int":"i","SInt32":"i","UInt32":"I","unsigned int":"I",
         "SInt64":"q","long long":"q","UInt64":"Q","unsigned long long":"Q","float":"f","double":"d"}

def typ(n):
    t=n["type"]
    return ALIASES.get(int(t[7:]),t) if t.startswith("common_") else t

def compile_tree(nodes):
    roots=[]
    stack=[]
    for n in nodes:
        depth=n["level"]
        if not 0<=depth<=len(stack):
            raise ValueError("invalid TypeTree depth")
        stack=stack[:depth]
        item=dict(n,children=[])
        (stack[-1]["children"] if stack else roots).append(item)
        stack.append(item)
    if len(roots)!=1:
        raise ValueError("expected one TypeTree root")
    return roots[0]

def decode_node(r,n):
    t=typ(n)
    children=n["children"]
    if t=="string":
        value=r.text()
    elif t=="Array":
        if len(children)!=2 or children[0]["name"]!="size" or children[1]["name"]!="data":
            raise ValueError("unknown array layout: "+n["name"])
        count=r.count(1000000)
        value=[decode_node(r,children[1]) for _ in range(count)]
    elif len(children)==1 and typ(children[0])=="Array":
        value=decode_node(r,children[0])
    elif t=="TypelessData":
        value={"hex":r.take(r.count(16000000)).hex()}
    elif children:
        value={}
        for child in children:
            name=child["name"]
            if name in value:
                raise ValueError("duplicate struct field "+name)
            value[name]=decode_node(r,child)
    elif t in FORMATS:
        fmt=FORMATS[t]
        if fmt in ("f","d"):
            import struct
            raw=r.take(struct.calcsize("<"+fmt))
            v=struct.unpack("<"+fmt,raw)[0]
            value=v if math.isfinite(v) else {"nonfinite_ieee754_hex":raw.hex()}
        else:
            value=r.num(fmt)
            if t=="bool" and value not in (0,1):
                raise ValueError("invalid bool")
    else:
        raise ValueError("unsupported TypeTree leaf: "+t+"/"+n["name"])
    if n["flags"] & 0x4000:
        r.align()
    return value

def decode_object(r,tree):
    value=decode_node(r,compile_tree(tree))
    if r.pos!=len(r.data):
        raise ValueError(f"object not fully consumed: {r.pos}/{len(r.data)}")
    return value

def summarize(value,depth=0):
    if isinstance(value,list):
        info={"count":len(value)}
        if value and depth<3:
            info["element"]=summarize(value[0],depth+1)
        return info
    if isinstance(value,dict):
        if depth>=4:
            return {"fields":list(value)}
        return {k:summarize(v,depth+1) for k,v in value.items()}
    return type(value).__name__

def schema_summary(tree):
    return [dict(level=n["level"],name=n["name"],type=typ(n),size=n["size"],align=bool(n["flags"]&0x4000))
            for n in tree]

def extract(raw):
    meta=verify_source("gamesettings",raw)
    header,payload=unpack(raw)
    selected={}
    for node in header["nodes"]:
        if node["flags"]!=4:
            continue
        sf=payload[node["offset"]:node["offset"]+node["size"]]
        _,types,objects=serialized(sf)
        for pid,obj in objects.items():
            t=types[obj["type_index"]]
            if t["class_id"]!=114:
                continue
            name=object_name(object_reader(sf,obj))
            if name not in TARGETS:
                continue
            if name in selected:
                raise ValueError("duplicate target: "+name)
            selected[name]=dict(path_id=pid,object=obj,tree=schema_summary(t["tree"]))
            print(json.dumps(dict(target=name,path_id=pid,object=obj,tree=schema_summary(t["tree"])),sort_keys=True),flush=True)
            try:
                value=decode_object(object_reader(sf,obj),t["tree"])
                selected[name].update(status="fully_decoded",data=value)
                print(json.dumps(dict(target=name,summary=summarize(value),consumed=obj["size"]),sort_keys=True),flush=True)
            except (ValueError,UnicodeError,KeyError,OverflowError) as exc:
                selected[name].update(status="failed",error=str(exc))
                print(json.dumps(dict(target=name,error=str(exc)),sort_keys=True),flush=True)
    if set(selected)!=set(TARGETS):
        raise ValueError("target coverage mismatch")
    return dict(schema=1,source=meta,targets=selected,ordinary_wild_decoded=all(
        selected[k]["status"]=="fully_decoded" for k in TARGETS[:2]),runtime_verified=False,pkl_generated=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path)
    g.add_argument("--public-pinned",action="store_true")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    out=a.output.resolve()
    roots=[HERE.parent]+([a.source.resolve()] if a.source else [])
    if any(r in (out,*out.parents) for r in roots):
        raise ValueError("output must be outside Hub/source")
    raw,_=read_input("gamesettings",a.source)
    result=extract(raw)
    with out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps(dict(status={k:v["status"] for k,v in result["targets"].items()},
                          ordinary_wild_decoded=result["ordinary_wild_decoded"]),sort_keys=True))
    if not result["ordinary_wild_decoded"]:
        raise SystemExit("ordinary wild objects not fully decoded")

if __name__=="__main__":
    main()
