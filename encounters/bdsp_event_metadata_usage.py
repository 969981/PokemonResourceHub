"""Audit v24 metadata usage lists for indirect event-handler references."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import struct
from bdsp_static_inventory import fetch
from bdsp_metadata_images import bind
from bdsp_native_call_windows import all_method_names

def audit(raw,meta):
    names=all_method_names(raw,meta)
    handlers={m["index"]:m for m in names.values() if m["type_name"]=="EvDataManager" and m["name"].startswith("EvCmd")}
    def table(header):
        off,size=struct.unpack_from("<II",raw,header)
        if off<32 or size%8 or off+size>len(raw):
            raise ValueError("usage table bounds")
        return off,size//8
    lo,nl=table(184)
    po,np=table(192)
    lists=list(struct.iter_unpack("<II",raw[lo:lo+nl*8]))
    pairs=list(struct.iter_unpack("<II",raw[po:po+np*8]))
    counts=Counter()
    dest={}
    by_handler=defaultdict(set)
    groups=[]
    for li,(start,count) in enumerate(lists):
        if start+count>np:
            raise ValueError("usage list bounds")
        hits=[]
        for pi in range(start,start+count):
            d,encoded=pairs[pi]
            kind=encoded>>29
            source=encoded&0x1fffffff
            if not 1<=kind<=6:
                raise ValueError("unknown metadata usage kind")
            if kind==3 and source>=meta["method_count"]:
                raise ValueError("method definition usage bounds")
            if d in dest and dest[d]!=(kind,source):
                raise ValueError("conflicting usage destination")
            dest[d]=(kind,source)
            counts[kind]+=1
            if kind==3 and source in handlers:
                by_handler[source].add(d)
                hits.append(dict(pair_index=pi,destination_index=d,method_index=source,handler=handlers[source]["name"],token=handlers[source]["token"]))
        if hits:
            groups.append(dict(list_index=li,pair_start=start,pair_count=count,handler_refs=hits))
    groups.sort(key=lambda g:(-len({h["method_index"] for h in g["handler_refs"]}),g["list_index"]))
    return dict(usage_list_count=nl,usage_pair_count=np,referenced_destinations=len(dest),usage_kind_counts=dict(counts),
        handler_definition_count=len(handlers),handlers_with_direct_methoddef_usage=len(by_handler),
        handler_usage_destinations=sum(len(x) for x in by_handler.values()),handler_usage_groups=groups,
        registration_verified=False,methodspec_resolved=False)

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
    report=audit(raw,bind(raw))
    report["source"]=src
    with out.open("x",encoding="utf-8") as f:
        json.dump(report,f)
    print(json.dumps({k:v for k,v in report.items() if k not in ("source","handler_usage_groups")}|
        {"group_count":len(report["handler_usage_groups"]),
        "top_groups":[dict(list_index=g["list_index"],pair_start=g["pair_start"],pair_count=g["pair_count"],
            handler_count=len(g["handler_refs"]),sample_handlers=[h["handler"] for h in g["handler_refs"][:8]]) for g in report["handler_usage_groups"][:12]]},sort_keys=True),flush=True)
if __name__=="__main__":
    main()
