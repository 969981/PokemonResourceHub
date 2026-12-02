"""Pinned BDSP Pml PersonalData source discovery and typed object inventory.

Do not infer species from row index. Only inspect candidate Unity containers
located in the exact pinned Git tree; emit derived schema and selected row
evidence rather than copying original asset bytes into Hub.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import urllib.request
from urllib.parse import quote

from bdsp_masterdata_inventory import REPO,PIN,PREFIX,object_name
from bdsp_unity_locator import unpack
from bdsp_underground_native import serialized,object_reader,container_entries
from bdsp_gamesettings_native import decode_object,schema_summary

PML=PREFIX+"Pml"
CANDIDATE=re.compile(r"personal|personaltable|personaldata",re.I)
FIELDS=re.compile(r"monsno|species|form|sex|gender|friendship|tokusei|ability",re.I)
SOURCE_MAX=32*1024*1024
# Discovered and decoded in accepted CI 46795255959 (artifact 15563278559).
PINNED_PERSONAL=dict(path=PML+"/personal_masterdatas",git_blob="edd98fb2f0d84d2b76de0ab0fbdf7da809708871",bytes=125957)

def git_tree(sha):
    url=f"https://api.github.com/repos/{REPO}/git/trees/{sha}"
    req=urllib.request.Request(url,headers={"Accept":"application/vnd.github+json","User-Agent":"PokemonResourceHub-PersonalAudit"})
    with urllib.request.urlopen(req,timeout=90) as f:data=json.load(f)
    if data.get("truncated") or not isinstance(data.get("tree"),list):
        raise ValueError("incomplete Git tree")
    if data.get("sha")!=sha and sha!=PIN:
        raise ValueError("unexpected tree identity")
    return data["tree"]

def discover(tree=git_tree):
    sha=PIN
    for part in PML.split("/"):
        matches=[r for r in tree(sha) if r["path"]==part and r["type"]=="tree"]
        if len(matches)!=1:raise ValueError("missing pinned directory component: "+part)
        sha=matches[0]["sha"]
    pending=[(PML,sha)];files=[];visited=0
    while pending:
        prefix,sha=pending.pop();visited+=1
        if visited>64:raise ValueError("Pml tree traversal budget")
        for row in tree(sha):
            path=prefix+"/"+row["path"]
            if row["type"]=="tree":pending.append((path,row["sha"]))
            elif row["type"]=="blob":
                files.append(dict(path=path,git_blob=row["sha"],bytes=row["size"]))
    return sorted(files,key=lambda r:r["path"])

def read_asset(row,root=None):
    path=row["path"];size=row["bytes"]
    if not 0<size<=SOURCE_MAX:raise ValueError("candidate size outside limit")
    if root is None:
        url=f"https://raw.githubusercontent.com/{REPO}/{PIN}/"+quote(path,safe="/")
        with urllib.request.urlopen(url,timeout=120) as f:raw=f.read(size+1)
    else:
        p=(root/path).resolve()
        if root not in p.parents:raise ValueError("unsafe source path")
        raw=p.read_bytes()
    if len(raw)!=size or hashlib.sha1(b"blob "+str(size).encode()+b"\0"+raw).hexdigest()!=row["git_blob"]:
        raise ValueError("candidate source identity mismatch")
    return raw

def array_evidence(value,path=()):
    if isinstance(value,dict):
        for k,v in value.items():yield from array_evidence(v,path+(k,))
    elif isinstance(value,list):
        if value and all(isinstance(x,dict) for x in value):
            keys=sorted({k for x in value for k in x})
            matched=[k for k in keys if FIELDS.search(k)]
            if matched:
                # Preserve explicit identifiers only. Never interpret array
                # ordinal as species or form.
                idkeys=[k for k in keys if re.fullmatch(r"monsno|species|speciesid|monsterNo",k,re.I)]
                selected=[]
                for i,row in enumerate(value):
                    if any(row.get(k) in (481,488) for k in idkeys):
                        selected.append(dict(ordinal=i,values={k:row[k] for k in matched if k in row and isinstance(row[k],(int,str))}))
                yield dict(path=list(path),count=len(value),fields=keys,matched_fields=matched,
                    explicit_species_keys=idkeys,target_rows=selected)
        # Walk nested object arrays without emitting their full content.
        for i,row in enumerate(value):
            if isinstance(row,(dict,list)):
                yield from array_evidence(row,path+(i,))

def inspect(raw,source):
    header,payload=unpack(raw);nodes=[]
    for node in header["nodes"]:
        if node["flags"]!=4:continue
        sf=payload[node["offset"]:node["offset"]+node["size"]]
        _,types,objects=serialized(sf)
        paths={}
        for pid,obj in objects.items():
            if types[obj["type_index"]]["class_id"]==142:
                _,_,entries=container_entries(object_reader(sf,obj))
                for e in entries:
                    if e["asset"]["file_id"]==0:paths.setdefault(e["asset"]["path_id"],[]).append(e["path"])
        rows=[]
        for pid,obj in objects.items():
            t=types[obj["type_index"]]
            if t["class_id"]!=114:continue
            reader=object_reader(sf,obj);name=object_name(reader)
            fields=[n["name"] for n in t["tree"] if FIELDS.search(n["name"])]
            row=dict(path_id=pid,name=name,paths=paths.get(pid,[]),object_bytes=obj["size"],
                object_sha256=hashlib.sha256(reader.data).hexdigest(),matched_fields=fields)
            if CANDIDATE.search(name) or fields:
                row["tree"]=schema_summary(t["tree"])
                try:
                    data=decode_object(object_reader(sf,obj),t["tree"])
                    row.update(status="fully_consumed",arrays=list(array_evidence(data)))
                except (ValueError,UnicodeError,KeyError,OverflowError) as exc:
                    row.update(status="decode_failed",error=str(exc))
            rows.append(row)
        nodes.append(dict(node=node["name"],object_count=len(objects),monobehaviours=rows))
    if not nodes:raise ValueError("no serialized nodes")
    return dict(source=source|dict(sha256=hashlib.sha256(raw).hexdigest()),nodes=nodes)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True);p.add_argument("--source",type=Path)
    p.add_argument("--discover",action="store_true",help="Optional fresh Git tree audit; normal replay uses accepted pinned blob")
    a=p.parse_args();root=a.source.resolve() if a.source else None
    files=discover() if a.discover else [PINNED_PERSONAL.copy()]
    candidates=[r for r in files if CANDIDATE.search(r["path"].rsplit("/",1)[-1])]
    if len(candidates)>32:raise ValueError("candidate budget exceeded")
    reports=[]
    for row in candidates:
        try:
            raw=read_asset(row,root)
            if not raw.startswith(b"UnityFS\0"):
                reports.append(dict(source=row,status="not_unityfs"));continue
            reports.append(inspect(raw,row))
        except (ValueError,UnicodeError,KeyError,OverflowError) as exc:
            reports.append(dict(source=row,status="failed",error=str(exc)))
    decoded=[o for r in reports for n in r.get("nodes",[]) for o in n["monobehaviours"] if o.get("status")=="fully_consumed"]
    result=dict(repository=REPO,commit=PIN,root=PML,files=files,candidates=candidates,reports=reports,
        source_selection="fresh_tree_discovery" if a.discover else "accepted_pinned_blob",
        decoded_objects=len(decoded),native_species_form_mapping_verified=False,personal_lookup_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps(dict(file_count=len(files),candidates=candidates,decoded_objects=len(decoded),
        object_evidence=[dict(name=o["name"],arrays=o["arrays"]) for o in decoded],
        failures=[r for r in reports if r.get("status")=="failed"]),sort_keys=True),flush=True)
    if not candidates or not decoded:raise ValueError("native PersonalData discovery incomplete")
if __name__=="__main__":main()
