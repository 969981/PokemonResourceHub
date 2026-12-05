"""Decode native BDSP UgMiniMap and generate using a fixed reference-calibrated policy.

No reference PKL or database is read during generation. Policy is not runtime-proven.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from bdsp_unity_locator import HERE,unpack
from bdsp_underground_native import serialized,object_reader,container_entries,decode_bundle
from bdsp_underground_reconstruction import reconstruct
import bdsp_pkl

MINI_PATH="assets/ugassets/datatable/ugminimap.asset"
GROUP_STAGE={1:5,2:7,3:0,4:3,5:0,6:2}
# Inferred by V3.4/V3.5 reference correlation, not enum names or runtime consumers.
ICON_CANDIDATES={
 (8,9):(1,2),(8,10):(3,),(8,11):(4,),(8,12):(5,),
 (8,13):(6,),(8,14):(8,16),(8,15):(7,18),(8,16):(9,),
 (8,17):(10,),(8,18):(11,13),(8,19):(12,),
 (0,5):(11,13),(0,2):(15,),(0,1):(14,),(0,3):(8,16),
 (0,7):(17,),(0,4):(7,18),(0,6):(19,),
}
SPECIES_STAGE={
 **{(s,0):4 for s in (458,72,73,116,211,283,318,339,340,170,171)},
 **{(s,0):3 for s in (215,225,361,362,365,459,363,364)},
 (422,1):2,(423,1):2,
}
EXPECTED={"bd":(94124,"a3e67576a9fafba57a9b3f50b779572d546c14a4",23379),
          "sp":(97184,"66329667bba95d59942ba06c0f87aee2d1cae790",24144)}

def parse_mini(r,tree):
    if [n["name"] for n in tree if n["level"]==1][-3:]!=["Map","Icon","MapGroup"]:
        raise ValueError("unexpected UgMiniMap TypeTree sheets")
    fields=[n["name"] for n in tree if n["level"]==4]
    if fields!=["mapGroupID","zoneid","MapOffset","IsPlayerPos","mapGroupID","zoneid","IsEast","ImagePos","Default","Open","ID","zoneid"]:
        raise ValueError("unexpected UgMiniMap TypeTree fields")
    r.pointer()
    r.num("B")
    r.align()
    r.pointer()
    if r.text()!="UgMiniMap":
        raise ValueError("unexpected object name")
    def boolean():
        v=r.num("B")
        r.align()
        if v not in (0,1):
            raise ValueError("invalid boolean")
        return v
    def vec():
        xy=[r.num("f"),r.num("f")]
        if not all(math.isfinite(v) for v in xy):
            raise ValueError("non-finite vector")
        return xy
    def map_row():
        return dict(mapGroupID=r.num("i"),zoneid=r.num("i"),MapOffset=vec(),IsPlayerPos=boolean())
    def icon_row():
        return dict(mapGroupID=r.num("i"),zoneid=r.num("i"),IsEast=boolean(),ImagePos=vec(),Default=r.num("i"),Open=r.num("i"))
    def group_row():
        return dict(ID=r.num("i"),zoneid=r.array(lambda:r.num("i")))
    maps,icons,groups=r.array(map_row),r.array(icon_row),r.array(group_row)
    if r.pos!=len(r.data):
        raise ValueError("UgMiniMap trailing data")
    return dict(Map=maps,Icon=icons,MapGroup=groups)

def read_mini(raw):
    header,payload=unpack(raw)
    node,=[x for x in header["nodes"] if x["flags"]==4]
    sf=payload[node["offset"]:node["offset"]+node["size"]]
    _,types,objects=serialized(sf)
    bundle,=[v for v in objects.values() if types[v["type_index"]]["class_id"]==142]
    _,_,entries=container_entries(object_reader(sf,bundle))
    e,=[x for x in entries if x["path"]==MINI_PATH]
    if e["asset"]["file_id"]!=0:
        raise ValueError("external UgMiniMap pointer")
    pid=e["asset"]["path_id"]
    obj=objects[pid]
    typ=types[obj["type_index"]]
    if pid!="-3768789292188087418" or obj["size"]!=4844 or typ["class_id"]!=114:
        raise ValueError("pinned UgMiniMap identity changed")
    mini=parse_mini(object_reader(sf,obj),typ["tree"])
    if tuple(len(mini[k]) for k in ("Map","Icon","MapGroup"))!=(110,75,6):
        raise ValueError("pinned UgMiniMap counts changed")
    return dict(path_id=pid,object=obj,**mini)

def make_policy(native,mini):
    by=lambda kind:[r for t in native["tables"] if t["kind"]==kind for r in t["rows"]]
    regions={t["name"]:t["rows"] for t in native["tables"] if t["kind"]=="region"}
    rand={r["id"]:r["FileName"] for r in by("randmark")}
    special=by("special")
    weights={r["monsno"]:r["flagrate"] for r in by("pokemon")}
    levels=[(r["MinLv"],r["MaxLv"]) for r in by("level")]
    zones={r["ZoneID"] for r in by("position")}
    group_map={}
    for g in mini["MapGroup"]:
        for zone in g["zoneid"]:
            if zone in group_map:
                raise ValueError("duplicate zone in map groups")
            group_map[zone]=g["ID"]
    room_min,candidates,forms,species_min={},{},{},{}
    if len({r["zoneid"] for r in mini["Icon"]})!=len(mini["Icon"]) or {r["zoneid"] for r in mini["Icon"]}!=zones:
        raise ValueError("icon/position zone coverage mismatch")
    for icon in mini["Icon"]:
        loc,gid=icon["zoneid"],icon["mapGroupID"]
        if group_map.get(loc)!=gid:
            raise ValueError("map group mismatch")
        ids=ICON_CANDIDATES[(icon["Default"],icon["Open"])]
        room_min[loc]=GROUP_STAGE[gid]
        candidates[loc]=ids
        for cid in ids:
            species={r["monsno"] for r in regions[rand[cid]] if any(w>0 for w in weights[r["monsno"]])}
            species.update(r["monsno"] for r in special if r["id"]==cid and (r["Dspecialrate"]>0 or r["Pspecialrate"]>0))
            for s in species:
                f=icon["IsEast"] if s in (422,423) else 0
                forms[loc,s]=f
                species_min[s,f]=SPECIES_STAGE.get((s,f),0)
    policy=dict(room_min=room_min,candidates=candidates,forms=forms,species_min=species_min,
                evidence="native_minimap_fixed_reference_calibrated_policy")
    return regions,rand,special,weights,levels,policy

def generate(raw):
    native=decode_bundle(raw)
    mini=read_mini(raw)
    args=make_policy(native,mini)
    result=dict(schema=1,reference_input_read=False,policy_runtime_verified=False,
                independent_native_policy=False,mini_counts={k:len(mini[k]) for k in ("Map","Icon","MapGroup")},
                group_rooms=dict(sorted(Counter(r["mapGroupID"] for r in mini["Icon"]).items())),
                editions={})
    outputs={}
    for edition in ("bd","sp"):
        doc=reconstruct(edition,*args)
        data=bdsp_pkl.encode(doc)
        blob=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
        slots=sum(len(a["slots"]) for a in doc["areas"])
        if (len(data),blob,slots)!=EXPECTED[edition]:
            raise ValueError("fixed-policy generation differs from pinned target: "+edition)
        outputs[edition]=data
        result["editions"][edition]=dict(bytes=len(data),git_blob=blob,sha256=hashlib.sha256(data).hexdigest(),
                                           slots=slots,areas=len(doc["areas"]),target_blob_identical=True)
    return result,outputs

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root,out=a.source.resolve(),a.output.resolve()
    if any(r in (out,*out.parents) for r in (HERE.parent,root)):
        raise ValueError("output must be outside source and Hub")
    manifest=json.loads((HERE/"manifest.json").read_text(encoding="utf-8"))
    meta,=[r for r in manifest["payload_index"] if r["game"]=="BDSP" and r["path"].endswith("/UnderGround/data/ugdata")]
    path=(root/meta["path"]).resolve()
    if root not in path.parents:
        raise ValueError("unsafe path")
    raw=path.read_bytes()
    if len(raw)!=meta["bytes"] or hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=meta["git_blob"]:
        raise ValueError("source hash mismatch")
    receipt,_=generate(raw)
    with out.open("x",encoding="utf-8") as f:
        json.dump(receipt,f,indent=2)
        f.write("\n")
    print(json.dumps(receipt,sort_keys=True))

if __name__=="__main__":
    main()
