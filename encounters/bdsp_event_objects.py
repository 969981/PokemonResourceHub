"""Recover BDSP event serialization layouts; keep opcode semantics unverified."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
from bdsp_static_inventory import fetch
from bdsp_unity_locator import unpack
from bdsp_underground_native import serialized,object_reader,container_entries
from bdsp_masterdata_inventory import object_name
from bdsp_gamesettings_native import decode_object,schema_summary,summarize

def inspect(raw):
    header,payload=unpack(raw)
    report=[]
    for node in header["nodes"]:
        if node["flags"]!=4:
            continue
        sf=payload[node["offset"]:node["offset"]+node["size"]]
        _,types,objects=serialized(sf)
        paths={}
        for pid,o in objects.items():
            if types[o["type_index"]]["class_id"]==142:
                _,_,entries=container_entries(object_reader(sf,o))
                for e in entries:
                    if e["asset"]["file_id"]==0:
                        paths.setdefault(e["asset"]["path_id"],[]).append(e["path"])
        groups={}
        rows=[]
        for pid,o in objects.items():
            ti=o["type_index"]
            t=types[ti]
            if t["class_id"]!=114:
                continue
            if ti not in groups:
                tree=schema_summary(t["tree"])
                groups[ti]=dict(type_index=ti,script_index=t["script_index"],tree=tree,
                    tree_sha256=hashlib.sha256(json.dumps(tree,sort_keys=True).encode()).hexdigest(),
                    count=0,decoded=0,errors={},sample_names=[],decoded_shape=None)
            g=groups[ti]
            g["count"]+=1
            r=object_reader(sf,o)
            name=object_name(r)
            if len(g["sample_names"])<8:
                g["sample_names"].append(name)
            row=dict(path_id=pid,name=name,paths=paths.get(pid,[]),type_index=ti,
                offset=o["offset"],bytes=o["size"],sha256=hashlib.sha256(r.data).hexdigest())
            try:
                data=decode_object(object_reader(sf,o),t["tree"])
                g["decoded"]+=1
                row.update(status="fully_consumed",data=data)
                if g["decoded_shape"] is None:
                    g["decoded_shape"]=summarize(data)
            except (ValueError,UnicodeError,struct.error,OverflowError,KeyError) as exc:
                error=str(exc)
                g["errors"][error]=g["errors"].get(error,0)+1
                row.update(status="unsupported",error=error)
            rows.append(row)
        report.append(dict(node=node["name"],object_count=len(objects),groups=list(groups.values()),rows=rows))
    if sum(len(n["rows"]) for n in report)!=1384 or sum(n["object_count"] for n in report)!=1389:
        raise ValueError("pinned event inventory coverage mismatch")
    return dict(nodes=report,runtime_verified=False,opcode_mapping_verified=False)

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
        raise ValueError("output must be outside Hub and source")
    raw,source=fetch("ev_script",root)
    result=inspect(raw)
    result["source"]=source
    with out.open("x",encoding="utf-8") as f:
        json.dump(result,f,allow_nan=False)
    for node in result["nodes"]:
        for group in node["groups"]:
            print(json.dumps(group,sort_keys=True),flush=True)
        print(json.dumps(dict(node=node["node"],monobehaviours=len(node["rows"]),
            statuses=dict(Counter(r["status"] for r in node["rows"])),type_groups=len(node["groups"]),
            opcode_mapping_verified=False),sort_keys=True),flush=True)

if __name__=="__main__":
    main()
