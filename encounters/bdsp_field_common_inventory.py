"""Locate actual FieldCommonParam-like objects and enum/field names in pinned native assets."""
import argparse
import json
from pathlib import Path
import re
import struct
from bdsp_masterdata_inventory import read_input,object_name
from bdsp_unity_locator import unpack
from bdsp_underground_native import serialized,object_reader
from bdsp_gamesettings_native import decode_object,schema_summary,summarize
from bdsp_static_inventory import fetch,metadata_inventory

MATCH=re.compile(r"fieldcommonparam|mvpokeenc(?:move)?rate|mvpoke.*rate",re.I)
def assets(raw,source):
    header,payload=unpack(raw)
    rows=[]
    scanned=0
    for node in header["nodes"]:
        if node["flags"]!=4:
            continue
        sf=payload[node["offset"]:node["offset"]+node["size"]]
        _,types,objects=serialized(sf)
        for pid,o in objects.items():
            t=types[o["type_index"]]
            if t["class_id"]!=114:
                continue
            scanned+=1
            name=object_name(object_reader(sf,o))
            hits=[n["name"] for n in t["tree"] if MATCH.search(n["name"])]
            if not MATCH.search(name) and not hits:
                continue
            row=dict(name=name,path_id=pid,node=node["name"],matched_fields=hits,
                source_blob=source["git_blob"],object_bytes=o["size"],tree=schema_summary(t["tree"]))
            try:
                row.update(status="fully_decoded",data=decode_object(object_reader(sf,o),t["tree"]))
            except (ValueError,UnicodeError,KeyError,OverflowError,struct.error) as exc:
                row.update(status="unsupported",error=str(exc))
            rows.append(row)
    return dict(scanned_monobehaviours=scanned,rows=rows)
def fields(raw):
    info=metadata_inventory(raw)
    strings=raw[info["string_offset"]:info["string_offset"]+info["string_bytes"]]
    def name(i):
        if not 0<=i<len(strings):
            raise ValueError("name index")
        end=strings.find(b"\0",i)
        if end<0:
            raise ValueError("name terminator")
        return strings[i:end].decode("utf-8")
    to,ts=struct.unpack_from("<II",raw,160)
    fo,fs=struct.unpack_from("<II",raw,96)
    if ts%92 or fs%12 or to+ts>len(raw) or fo+fs>len(raw):
        raise ValueError("table bounds")
    out=[]
    for ti in range(ts//92):
        p=to+ti*92
        n,ns=map(name,struct.unpack_from("<II",raw,p))
        start=struct.unpack_from("<i",raw,p+36)[0]
        count=struct.unpack_from("<H",raw,p+72)[0]
        if count and not 0<=start<=fs//12-count:
            raise ValueError("field range")
        for fi in range(start,start+count):
            ni,typ,token=struct.unpack_from("<IiI",raw,fo+fi*12)
            f=name(ni)
            if MATCH.search(n) or MATCH.search(f):
                out.append(dict(type_index=ti,type_name=n,namespace=ns,field_index=fi,field_name=f,field_type_index=typ,token=token))
    return out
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
    if out.exists() or any(r in (out,*out.parents) for r in (root,hub) if r is not None):
        raise ValueError("new output must be outside Hub/source")
    raw,src=fetch("metadata",root)
    result=dict(metadata_source=src,metadata_fields=fields(raw),assets={},runtime_verified=False)
    for key in ("gamesettings","masterdatas"):
        raw,source=read_input(key,root)
        result["assets"][key]=assets(raw,source)
    with out.open("x",encoding="utf-8") as f:
        json.dump(result,f,allow_nan=False)
    print(json.dumps(dict(metadata_fields=result["metadata_fields"],assets={k:dict(scanned=v["scanned_monobehaviours"],
        candidates=[{x:y for x,y in r.items() if x not in ("tree","data")}|
          {"shape":summarize(r["data"]) if "data" in r else None} for r in v["rows"]]) for k,v in result["assets"].items()},
        runtime_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":
    main()
