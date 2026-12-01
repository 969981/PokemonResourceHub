"""Pinned BDSP masterdata typed tables and gamesettings object inventory."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import urllib.request
from urllib.parse import quote
from bdsp_unity_locator import HERE, unpack
from bdsp_underground_native import serialized, object_reader, container_entries

REPO="969981/BDSP_Resources"
PIN="9f4f1fffc210919fd1ee0fa1362476ca52293e30"
PREFIX="1.3.0/5146edd5f9d0579a488ea31d0610e859_NCA/1/Data/StreamingAssets/AssetAssistant/"
SOURCES={
 "masterdatas":("Dpr/masterdatas",449274,"c2d291092b95212d18761ee79161df2af4ef3947"),
 "gamesettings":("Dpr/scriptableobjects/gamesettings",18056668,"cc7d7cb9ba6c166303915ac0d809d2ab16df2821"),
}
MATCH=re.compile(r"encount|encounter|zone.?data|zone.?id|randmark|ugroom|ugzone|ugmap|honeytree|safari|swarm|outbreak|trophy|greatmarsh",re.I)
WARP=re.compile(r"MapWarp_UGSPACE(?:[0-9]{2}|L[0-9]{2})$")
FIELD_NAMES={
 "HoneyTree":["ZoneID","HoneyStartFlag","HoneyPosXZ","Big","Normal","None","Super"],
 "UgJumpPos":["ID","MapGroupID","ZoneID","Locators"],
 "warp":["Position","GruopID","Size","WarpZone","WarpIndex","InputDir","FlagIndex","ScriptLabel","ExitLabel","ConnectionName"],
}

def verify_source(key,raw):
    path,size,blob=SOURCES[key]
    if len(raw)!=size or hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=blob:
        raise ValueError("source identity mismatch: "+key)
    return dict(repository=REPO,commit=PIN,path=PREFIX+path,bytes=size,git_blob=blob,sha256=hashlib.sha256(raw).hexdigest())

def read_input(key,source=None):
    path,size,_=SOURCES[key]
    if source is None:
        url="https://raw.githubusercontent.com/"+REPO+"/"+PIN+"/"+quote(PREFIX+path,safe="/")
        with urllib.request.urlopen(url,timeout=120) as f:
            raw=f.read(size+1)
    else:
        root=source.resolve()
        p=(root/PREFIX/path).resolve()
        if root not in p.parents:
            raise ValueError("unsafe path")
        raw=p.read_bytes()
    return raw,verify_source(key,raw)

def object_name(r):
    r.pointer()
    r.num("B")
    r.align()
    r.pointer()
    return r.text()

def vec(r,n):
    v=[r.num("f") for _ in range(n)]
    if not all(math.isfinite(x) for x in v):
        raise ValueError("non-finite vector")
    return v

def decode_rows(r,name,tree):
    kind="warp" if WARP.fullmatch(name) else name
    fields=[n["name"] for n in tree if n["level"]==4]
    if fields!=FIELD_NAMES[kind]:
        raise ValueError("unexpected TypeTree: "+name)
    if kind=="HoneyTree":
        result={
            "HoneyTreeIndex":r.array(lambda:dict(ZoneID=r.num("i"),HoneyStartFlag=r.num("i"),HoneyPosXZ=vec(r,2))),
            "HoneyTreeShake":r.array(lambda:{k:r.num("i") for k in ("Big","Normal","None","Super")}),
        }
    elif kind=="UgJumpPos":
        result={"Data":r.array(lambda:dict(ID=r.num("i"),MapGroupID=r.num("i"),ZoneID=r.num("i"),Locators=vec(r,2)))}
    else:
        def warp():
            return dict(Position=vec(r,3),GruopID=r.num("i"),Size=vec(r,2),
                        **{k:r.num("i") for k in FIELD_NAMES["warp"][3:-1]},ConnectionName=r.text())
        result={"Data":r.array(warp)}
    if r.pos!=len(r.data):
        raise ValueError("object tail: "+name)
    return result

def inspect(raw,key):
    source=verify_source(key,raw)
    header,payload=unpack(raw)
    inventories=[]
    typed={}
    for node in header["nodes"]:
        if node["flags"]!=4:
            continue
        sf=payload[node["offset"]:node["offset"]+node["size"]]
        meta,types,objects=serialized(sf)
        paths={}
        for obj in objects.values():
            if types[obj["type_index"]]["class_id"]==142:
                _,_,entries=container_entries(object_reader(sf,obj))
                for e in entries:
                    if e["asset"]["file_id"]==0:
                        paths.setdefault(e["asset"]["path_id"],[]).append(e["path"])
        entries=[]
        for pid,obj in objects.items():
            t=types[obj["type_index"]]
            if t["class_id"]!=114:
                continue
            r=object_reader(sf,obj)
            name=object_name(r)
            fields=[n["name"] for n in t["tree"] if n["level"]>=1]
            matched=sorted(set(x for x in [name,*paths.get(pid,[]),*fields] if MATCH.search(x)))
            entry=dict(path_id=pid,name=name,paths=paths.get(pid,[]),**obj,matched=matched)
            if matched:
                entry["type_tree"]=t["tree"]
            entries.append(entry)
            if key=="masterdatas" and (name in ("HoneyTree","UgJumpPos") or WARP.fullmatch(name)):
                if name in typed:
                    raise ValueError("duplicate target object")
                typed[name]=dict(path_id=pid,object=obj,paths=paths.get(pid,[]),type_tree=t["tree"],sheets=decode_rows(r,name,t["tree"]))
        inventories.append(dict(node=node,metadata=meta,type_count=len(types),object_count=len(objects),
                                monobehaviours=entries,matched_count=sum(bool(e["matched"]) for e in entries)))
    if not inventories:
        raise ValueError("no serialized objects found")
    if key=="masterdatas":
        if len(inventories)!=1 or (inventories[0]["type_count"],inventories[0]["object_count"])!=(36,1176):
            raise ValueError("masterdatas inventory count mismatch")
        if set(typed)!={"HoneyTree","UgJumpPos",*(f"MapWarp_UGSPACE{i:02d}" for i in range(1,69)),*(f"MapWarp_UGSPACEL{i:02d}" for i in range(1,8))}:
            raise ValueError("masterdatas target coverage mismatch")
        if len(typed["HoneyTree"]["sheets"]["HoneyTreeIndex"])!=21 or len(typed["UgJumpPos"]["sheets"]["Data"])!=169:
            raise ValueError("masterdatas row count mismatch")
    return dict(schema=1,source=source,header=header,inventory=inventories,typed=typed,
                ordinary_wild_decoded=False,runtime_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind",choices=SOURCES)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path)
    g.add_argument("--public-pinned",action="store_true")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    out=a.output.resolve()
    roots=[HERE.parent]+([a.source.resolve()] if a.source else [])
    if any(r in (out,*out.parents) for r in roots):
        raise ValueError("output must be outside Hub/source")
    raw,_=read_input(a.kind,a.source)
    result=inspect(raw,a.kind)
    with out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps(dict(kind=a.kind,containers=[dict(node=x["node"]["name"],types=x["type_count"],objects=x["object_count"],
        matched=x["matched_count"],candidates=[dict(name=e["name"],paths=e["paths"],matched=e["matched"][:12]) for e in x["monobehaviours"] if e["matched"] and not e["name"].startswith(("PlaceData_","MapWarp_","StopData_"))][:100]) for x in result["inventory"]],
        typed_counts={k:{s:len(r) for s,r in t["sheets"].items()} for k,t in result["typed"].items() if k in ("HoneyTree","UgJumpPos")},
        warp_objects=sum(bool(WARP.fullmatch(n)) for n in result["typed"]),ordinary_wild_decoded=False),sort_keys=True))

if __name__=="__main__":
    main()
