"""BDSP pinned Underground SerializedFile v21 and typed encounter tables."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import math
from bdsp_unity_locator import HERE, EXPECTED, unpack, Reader as BEReader

class Reader(BEReader):
    def num(self, fmt):
        return struct.unpack("<"+fmt,self.take(struct.calcsize("<"+fmt)))[0]
    def align(self):
        self.take((-self.pos)%4)
    def count(self, maximum=100000):
        n=self.num("i")
        if not 0<=n<=maximum:
            raise ValueError("invalid array count")
        return n
    def text(self):
        s=self.take(self.count(1000000)).decode("utf-8")
        self.align()
        return s
    def array(self, fn):
        return [fn() for _ in range(self.count())]
    def pointer(self):
        return dict(file_id=self.num("i"),path_id=str(self.num("q")))

COMMON={49:"Array",55:"Base",81:"char",106:"data",155:"first",161:"float",222:"int",241:"map",263:"MonoBehaviour",349:"m_Enabled",374:"m_GameObject",427:"m_Name",490:"m_Script",543:"pair",564:"PPtr<GameObject>",616:"PPtr<MonoScript>",633:"PPtr<Object>",778:"second",795:"size",814:"SInt64",840:"string",928:"UInt8",981:"vector",997:"Vector3f"}
def name_at(strings,offset):
    if offset & 0x80000000:
        k=offset & 0x7fffffff
        return COMMON.get(k,"common_"+str(k))
    if offset>=len(strings) or b"\0" not in strings[offset:]:
        raise ValueError("invalid TypeTree string offset")
    return strings[offset:strings.index(b"\0",offset)].decode("utf-8")

def serialized(raw):
    h=BEReader(raw)
    metadata,size,version,data_offset=(h.num("I") for _ in range(4))
    if version!=21 or size!=len(raw) or h.take(1)!=b"\0" or metadata+20>data_offset or data_offset>size:
        raise ValueError("unsupported SerializedFile")
    r=Reader(raw[20:20+metadata])
    unity=r.string()
    platform=r.num("i")
    if r.num("B")!=1:
        raise ValueError("TypeTree required")
    types=[]
    for _ in range(r.count(10000)):
        cid,strip,script=r.num("i"),r.num("B"),r.num("h")
        if cid==114:
            r.take(16)
        r.take(16)
        n,ns=r.count(),r.count(1000000)
        nodes=[struct.unpack("<HBBIIiiiQ",r.take(32)) for _ in range(n)]
        strings=r.take(ns)
        tree=[dict(level=x[1],type=name_at(strings,x[3]),name=name_at(strings,x[4]),size=x[5],flags=x[7]) for x in nodes]
        r.take(4*r.count())
        types.append(dict(class_id=cid,script_index=script,tree=tree))
    objects={}
    for _ in range(r.count()):
        r.align()
        pid=str(r.num("q"))
        off,length,tid=r.num("I")+data_offset,r.num("I"),r.num("i")
        if pid in objects or not 0<=tid<len(types) or off+length>size:
            raise ValueError("invalid object entry")
        objects[pid]=dict(offset=off,size=length,type_index=tid)
    intervals=sorted((v["offset"],v["offset"]+v["size"]) for v in objects.values())
    if any(b>c for (_,b),(c,_) in zip(intervals,intervals[1:])):
        raise ValueError("overlapping objects")
    return dict(unity=unity,platform=platform,version=version,data_offset=data_offset),types,objects

def object_reader(raw,obj):
    return Reader(raw[obj["offset"]:obj["offset"]+obj["size"]])

def container_entries(r):
    bundle_name=r.text()
    preload=r.array(r.pointer)
    def entry():
        path=r.text()
        index,length=r.num("i"),r.num("i")
        if index<0 or length<0 or index+length>len(preload):
            raise ValueError("invalid preload span")
        return dict(path=path,preload_index=index,preload_size=length,asset=r.pointer())
    entries=r.array(entry)
    if len({x["path"] for x in entries})!=len(entries):
        raise ValueError("duplicate container path")
    return bundle_name,len(preload),entries

FIELDS={
 "region":("monsno","version","zukanflag"),
 "position":("ZoneID","Locator"),
 "special":("id","monsno","version","Dspecialrate","Pspecialrate"),
 "randmark":("id","FileName","size","min","max","smax","mmax","lmax","llmax","watermax","typerate"),
 "pokemon":("monsno","type1ID","type2ID","size","movetype","reactioncode","move_rate","submove_rate","reaction","flagrate","rateup"),
 "level":("MinLv","MaxLv"),
}
def kind_for(name):
    if name.startswith("UgEncount_"):
        return "region"
    return {"UgPokemonPos":"position","UgSpecialPokemon":"special","UgRandMark":"randmark","UgPokemonData":"pokemon","UgEncountLevel":"level"}[name]

def row(r,kind):
    def ints(keys):
        return {k:r.num("i") for k in keys}
    def int_array():
        return r.array(lambda:r.num("i"))
    if kind=="position":
        return dict(ZoneID=r.num("i"),Locator=r.array(lambda:[r.num("f") for _ in range(3)]))
    if kind=="randmark":
        return dict(id=r.num("i"),FileName=r.text(),**ints(FIELDS[kind][2:-1]),typerate=int_array())
    if kind=="pokemon":
        return dict(**ints(FIELDS[kind][:5]),**{k:int_array() for k in FIELDS[kind][5:-1]},rateup=r.num("i"))
    return ints(FIELDS[kind])

def decode_target(r,tree,expected_path):
    game_object=r.pointer()
    enabled=r.num("B")
    r.align()
    script=r.pointer()
    name=r.text()
    if name.lower()+".asset"!=expected_path.rsplit("/",1)[-1]:
        raise ValueError("object name mismatch")
    kind=kind_for(name)
    fields=tuple(n["name"] for n in tree if n["level"]==4)
    if fields!=FIELDS[kind]:
        raise ValueError("TypeTree field mismatch: "+name)
    rows=r.array(lambda:row(r,kind))
    if r.pos!=len(r.data):
        raise ValueError("object not fully consumed: "+name)
    return dict(name=name,kind=kind,game_object=game_object,enabled=enabled,script=script,rows=rows)

def decode_bundle(raw):
    header,payload=unpack(raw)
    nodes=[x for x in header["nodes"] if x["flags"]==4]
    if len(nodes)!=1:
        raise ValueError("expected one serialized node")
    node=nodes[0]
    sf=payload[node["offset"]:node["offset"]+node["size"]]
    meta,types,objects=serialized(sf)
    bundles=[(pid,obj) for pid,obj in objects.items() if types[obj["type_index"]]["class_id"]==142]
    if len(bundles)!=1:
        raise ValueError("expected one AssetBundle")
    bundle,preload,entries=container_entries(object_reader(sf,bundles[0][1]))
    selected=[e for e in entries if e["path"] in EXPECTED]
    if len(selected)!=17 or {e["path"] for e in selected}!=EXPECTED:
        raise ValueError("target paths missing")
    tables=[]
    ids=set()
    for e in selected:
        ptr=e["asset"]
        pid=ptr["path_id"]
        if ptr["file_id"]!=0 or pid in ids or pid not in objects:
            raise ValueError("unresolved target pointer")
        ids.add(pid)
        obj=objects[pid]
        typ=types[obj["type_index"]]
        if typ["class_id"]!=114:
            raise ValueError("expected MonoBehaviour")
        data=decode_target(object_reader(sf,obj),typ["tree"],e["path"])
        tables.append(dict(path=e["path"],path_id=pid,object=obj,type_tree=typ["tree"],**data))
    counts={k:sum(len(t["rows"]) for t in tables if t["kind"]==k) for k in FIELDS}
    expected=dict(region=491,position=75,special=77,randmark=20,pokemon=493,level=9)
    if counts!=expected or len(types)!=44 or len(objects)!=392 or len(entries)!=28 or preload!=410:
        raise ValueError("pinned object count mismatch")
    by_kind=lambda k:[r for t in tables if t["kind"]==k for r in t["rows"]]
    pokemon=by_kind("pokemon")
    if {x["monsno"] for x in pokemon}!=set(range(1,494)) or any(len(x["flagrate"])!=6 for x in pokemon):
        raise ValueError("pokemon coverage mismatch")
    pos=by_kind("position")
    if sum(len(x["Locator"]) for x in pos)!=1500 or any(not math.isfinite(v) for x in pos for xyz in x["Locator"] for v in xyz):
        raise ValueError("position coverage mismatch")
    region_names={t["name"] for t in tables if t["kind"]=="region"}
    if {x["FileName"] for x in by_kind("randmark")}!=region_names:
        raise ValueError("randmark target mismatch")
    return dict(schema=1,serialized_file=node["name"],metadata=meta,type_count=len(types),object_count=len(objects),bundle=bundle,preload_count=preload,container_count=len(entries),counts=counts,positions=1500,tables=tables,runtime_verified=False,pkl_generated=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    source,output=a.source.resolve(),a.output.resolve()
    if any(r in (output,*output.parents) for r in (HERE.parent,source)):
        raise ValueError("output must be outside source and Hub")
    m=json.loads((HERE/"manifest.json").read_text(encoding="utf-8"))
    meta,=[r for r in m["payload_index"] if r["game"]=="BDSP" and r["path"].endswith("/UnderGround/data/ugdata")]
    path=(source/meta["path"]).resolve()
    if source not in path.parents:
        raise ValueError("unsafe source path")
    raw=path.read_bytes()
    if len(raw)!=meta["bytes"] or hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=meta["git_blob"]:
        raise ValueError("source hash mismatch")
    doc=decode_bundle(raw)
    doc["source"]=meta
    doc["sha256"]=hashlib.sha256(raw).hexdigest()
    with output.open("x",encoding="utf-8") as f:
        json.dump(doc,f,indent=2,allow_nan=False)
        f.write("\n")

if __name__=="__main__":
    main()
