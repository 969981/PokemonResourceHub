"""Pinned BDSP event/IL2CPP candidate inventory, not a runtime encounter decoder."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import urllib.request
from urllib.parse import quote
from bdsp_unity_locator import unpack
from bdsp_underground_native import serialized, object_reader, container_entries
from bdsp_masterdata_inventory import REPO, PIN, PREFIX, read_input, object_name

NCA=PREFIX.split("StreamingAssets/")[0]
INPUTS={
    "ev_script":(PREFIX+"Dpr/ev_script",552043,"af018a5221a00fdad859f851043abab4e73ef968"),
    "metadata":(NCA+"Managed/Metadata/global-metadata.dat",12496504,"e30619aa33912535fe82e12f09bc2fba97684be7"),
}
PATTERNS={
    "roaming":re.compile(r"mvpoke|roam(?:ing|er)|move(?:ment)?poke|mesprit|cresselia",re.I),
    "legendary":re.compile(r"legend(?:ary)?poke|legendary|ramanas|hidenoseki|dialga|palkia|arceus|giratina",re.I),
    "fixed":re.compile(r"fixedpoke|fixedencount|staticencount|symbolencount|stationary|eventencount|encount(?:pokemon|poke)|pokemon(?:battle|encount)|poke(?:battle|encount)",re.I),
}
TOKEN=re.compile(rb"[A-Za-z_][A-Za-z0-9_./-]{3,255}")

def fetch(kind,root=None):
    path,n,blob=INPUTS[kind]
    if root is None:
        url="https://raw.githubusercontent.com/"+REPO+"/"+PIN+"/"+quote(path,safe="/")
        with urllib.request.urlopen(url,timeout=120) as f:
            raw=f.read(n+1)
    else:
        p=(root/path).resolve()
        if root not in p.parents:
            raise ValueError("unsafe source path")
        raw=p.read_bytes()
    if len(raw)!=n or hashlib.sha1(b"blob "+str(n).encode()+b"\0"+raw).hexdigest()!=blob:
        raise ValueError("source identity mismatch: "+kind)
    return raw,dict(repository=REPO,commit=PIN,path=path,bytes=n,git_blob=blob,sha256=hashlib.sha256(raw).hexdigest())

def categories(s):
    return [k for k,p in PATTERNS.items() if p.search(s)]

def token_hits(raw,base=0):
    for m in TOKEN.finditer(raw):
        s=m.group().decode("ascii")
        tags=categories(s)
        if tags:
            yield dict(identifier=s,offset=base+m.start(),categories=tags)

def metadata_inventory(raw):
    if len(raw)<32:
        raise ValueError("metadata header truncated")
    magic,version,_,_,_,_,offset,size=struct.unpack_from("<8I",raw)
    if magic!=0xFAB11BAF or not 16<=version<=40:
        raise ValueError("unsupported IL2CPP metadata signature/version")
    if offset<32 or size<=0 or offset+size>len(raw):
        raise ValueError("metadata identifier string table out of bounds")
    hits=[]
    for m in re.finditer(rb"[^\x00]+",raw[offset:offset+size]):
        b=m.group()
        if len(b)>256 or not re.fullmatch(rb"[A-Za-z_][A-Za-z0-9_./+<>\x60-]*",b):
            continue
        s=b.decode("ascii")
        tags=categories(s)
        if tags:
            hits.append(dict(identifier=s,offset=offset+m.start(),string_index=m.start(),categories=tags))
    return dict(version=version,string_offset=offset,string_bytes=size,identifiers=hits,
                evidence_scope="metadata_identifier_only_not_method_or_callgraph")

def unity_inventory(raw,kind):
    header,payload=unpack(raw)
    nodes=[]
    for node in header["nodes"]:
        if node["flags"]!=4:
            continue
        sf=payload[node["offset"]:node["offset"]+node["size"]]
        # Even on an unsupported SerializedFile version keep raw decoded-node token
        # offsets distinct from object-attributed evidence.
        item=dict(node=node["name"],node_offset=node["offset"],raw_tokens=list(token_hits(sf)),objects=[],status="not_parsed")
        try:
            meta,types,objects=serialized(sf)
            paths={}
            for pid,obj in objects.items():
                if types[obj["type_index"]]["class_id"]==142:
                    _,_,entries=container_entries(object_reader(sf,obj))
                    for e in entries:
                        if e["asset"]["file_id"]==0:
                            paths.setdefault(e["asset"]["path_id"],[]).append(e["path"])
            counts=Counter()
            for pid,obj in objects.items():
                typ=types[obj["type_index"]]
                cid=typ["class_id"]
                counts[cid]+=1
                name=None
                try:
                    reader=object_reader(sf,obj)
                    if cid==114:
                        name=object_name(reader)
                    elif cid==49:
                        name=reader.text()
                except (ValueError,UnicodeError,struct.error):
                    pass
                fields=[n["name"] for n in typ["tree"] if categories(n["name"])]
                names=[s for s in [name,*paths.get(pid,[])] if s and categories(s)]
                hits=[]
                # Scan event objects and potential configuration objects, not textures.
                if kind=="ev_script" and cid in (49,114):
                    hits=list(token_hits(sf[obj["offset"]:obj["offset"]+obj["size"]],obj["offset"]))
                if fields or names or hits or (kind=="ev_script" and cid in (49,114)):
                    item["objects"].append(dict(path_id=pid,class_id=cid,name=name,paths=paths.get(pid,[]),
                        object_offset=obj["offset"],object_bytes=obj["size"],matched_fields=fields,matched_names=names,
                        tokens=hits))
            item.update(status="parsed",class_counts=dict(counts),object_count=len(objects),type_count=len(types))
        except (ValueError,UnicodeError,struct.error,KeyError) as exc:
            item.update(status="unsupported_serialized_file",error=str(exc))
        nodes.append(item)
    if not nodes:
        raise ValueError("no serialized nodes")
    return dict(engine=header["engine"],nodes=nodes,evidence_scope="native_container_object_and_token_candidates")

def summary(result):
    meta=result["metadata"]
    print(json.dumps(dict(kind="metadata",version=meta["version"],string_bytes=meta["string_bytes"],
        category_counts=dict(Counter(c for h in meta["identifiers"] for c in h["categories"])),
        candidates=sorted({h["identifier"] for h in meta["identifiers"]})[:200]),sort_keys=True),flush=True)
    for kind in ("ev_script","gamesettings","masterdatas"):
        info=result[kind]
        for node in info.get("nodes",[]):
            hits=[h for o in node["objects"] for h in o["tokens"]]
            print(json.dumps(dict(kind=kind,node=node["node"],status=node["status"],class_counts=node.get("class_counts",{}),
                object_count=node.get("object_count"),raw_token_count=len(node["raw_tokens"]),
                object_token_count=len(hits),object_names=[o["name"] for o in node["objects"] if o["name"]][:100],
                candidates=sorted({h["identifier"] for h in hits+node["raw_tokens"]})[:200],
                error=node.get("error")),sort_keys=True),flush=True)
        if "error" in info:
            print(json.dumps(dict(kind=kind,status="unsupported_unity_container",error=info["error"])),flush=True)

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
    if any(r in (out,*out.parents) for r in (hub,root) if r is not None):
        raise ValueError("output must be outside Hub and source")
    result=dict(schema=1,runtime_verified=False,static_encounters_generated=False)
    raw,src=fetch("metadata",root)
    result["metadata"]=dict(source=src,**metadata_inventory(raw))
    for kind in ("ev_script","gamesettings","masterdatas"):
        raw,src=fetch(kind,root) if kind=="ev_script" else read_input(kind,root)
        try:
            result[kind]=dict(source=src,**unity_inventory(raw,kind))
        except (ValueError,UnicodeError,struct.error) as exc:
            result[kind]=dict(source=src,error=str(exc))
    with out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")
    summary(result)
    print("PASS pinned input identities and metadata string-table inventory; Unity decode status reported separately; no runtime proof",flush=True)

if __name__=="__main__":
    main()
