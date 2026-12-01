"""Recover metadata enum constants and correlate raw event operands without asserting dispatch."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import re
import sqlite3
import struct
from bdsp_static_inventory import fetch,metadata_inventory
from bdsp_metadata_images import bind

FORMATS={"SByte":"b","Byte":"B","Int16":"h","UInt16":"H","Int32":"i","UInt32":"I","Int64":"q","UInt64":"Q"}

def normalized(name):
    s=re.sub(r"[^a-z0-9]","",name.lower())
    for prefix in ("evcmd","evcommand","eventcommand","command","cmd"):
        if s.startswith(prefix) and len(s)>len(prefix):
            return s[len(prefix):]
    return s

def extract(raw,meta):
    info=metadata_inventory(raw)
    so,ss=info["string_offset"],info["string_bytes"]
    strings=raw[so:so+ss]
    def name(index):
        if not 0<=index<len(strings):
            raise ValueError("string index bounds")
        end=strings.find(b"\0",index)
        if end<0:
            raise ValueError("unterminated string")
        return strings[index:end].decode("utf-8")
    def table(header,stride):
        off,size=struct.unpack_from("<II",raw,header)
        if off<32 or off+size>len(raw) or size%stride:
            raise ValueError("table bounds")
        return off,size//stride
    to,nt=table(160,92)
    fo,nf=table(96,12)
    do,nd=table(64,12)
    data_off,data_size=table(72,1)
    if nt!=meta["type_count"]:
        raise ValueError("type count mismatch")
    owners=[None]*nt
    for image in meta["images"]:
        for ti in range(image["type_start"],image["type_start"]+image["type_count"]):
            if owners[ti] is not None:
                raise ValueError("image overlap")
            owners[ti]=image["name"]
    if any(x is None for x in owners):
        raise ValueError("image gap")
    types=[]
    byval=defaultdict(set)
    for ti in range(nt):
        p=to+ti*92
        n,ns,typ=struct.unpack_from("<IIi",raw,p)
        n,ns=name(n),name(ns)
        start=struct.unpack_from("<i",raw,p+36)[0]
        count=struct.unpack_from("<H",raw,p+72)[0]
        bits,token=struct.unpack_from("<II",raw,p+84)
        if token>>24!=2 or (count and not 0<=start<=nf-count):
            raise ValueError("type field range")
        types.append(dict(index=ti,name=n,namespace=ns,image=owners[ti],field_start=start,field_count=count,is_enum=bool(bits&2),token=token))
        if ns=="System" and n in FORMATS:
            byval[typ].add(n)
    fields=[]
    for fi in range(nf):
        n,t,token=struct.unpack_from("<IiI",raw,fo+fi*12)
        if token>>24!=4:
            raise ValueError("field token")
        fields.append((name(n),t,token))
    defaults={}
    for di in range(nd):
        fi,t,idx=struct.unpack_from("<iii",raw,do+di*12)
        if not 0<=fi<nf or fi in defaults:
            raise ValueError("field default identity")
        defaults[fi]=(t,idx)
    enums=[]
    for typ in types:
        if not typ["is_enum"] or not typ["field_count"]:
            continue
        start=typ["field_start"]
        fs=list(range(start,start+typ["field_count"]))
        underlying=[fields[i][1] for i in fs if fields[i][0]=="value__"]
        underlying_names=set().union(*(byval.get(i,set()) for i in underlying))
        members=[]
        for fi in fs:
            n,t,token=fields[fi]
            if n=="value__":
                continue
            member=dict(name=n,field_index=fi,token=token,field_type_index=t,value=None)
            if fi in defaults:
                dtype,idx=defaults[fi]
                member.update(default_type_index=dtype,data_index=idx)
                possible=byval.get(dtype,set())
                if len(possible)!=1 and len(underlying_names)==1:
                    possible=underlying_names
                if len(possible)==1 and idx>=0:
                    fmt=FORMATS[next(iter(possible))]
                    size=struct.calcsize("<"+fmt)
                    if idx+size>data_size:
                        raise ValueError("enum default bounds")
                    member["value"]=struct.unpack_from("<"+fmt,raw,data_off+idx)[0]
                    member["value_type"]=next(iter(possible))
            members.append(member)
        enums.append(dict(**typ,underlying_candidates=sorted(underlying_names),members=members))
    return enums

def correlate(enums,methods,opcodes,arg_types):
    handlers=defaultdict(list)
    for m in methods:
        if m["type_name"]=="EvDataManager" and m["name"].startswith("EvCmd"):
            handlers[normalized(m["name"])].append(m)
    ranked=[]
    for e in enums:
        if e["image"]!="Assembly-CSharp.dll":
            continue
        values={m["value"] for m in e["members"] if m["value"] is not None}
        overlap=values&set(opcodes)
        pairs=[]
        for m in e["members"]:
            ms=handlers.get(normalized(m["name"]),[])
            if len(ms)==1 and m["value"] in opcodes:
                pairs.append(dict(opcode_candidate=m["value"],enum_member=m["name"],field_token=m["token"],
                                  handler=ms[0]["name"],method_index=ms[0]["method_index"],method_token=ms[0]["token"],
                                  occurrences=opcodes[m["value"]]))
        if not pairs and not ("ev" in (e["namespace"]+"."+e["name"]).lower() and overlap):
            continue
        ranked.append(dict(type_name=e["name"],namespace=e["namespace"],type_index=e["index"],members=len(e["members"]),
            decoded_values=len(values),observed_opcode_overlap=len(overlap),unique_handler_name_matches=len(pairs),
            matches=pairs,observed_argtype_overlap=len(values&set(arg_types))))
    ranked.sort(key=lambda e:(e["unique_handler_name_matches"],e["observed_opcode_overlap"]),reverse=True)
    return ranked

def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path)
    g.add_argument("--public-pinned",action="store_true")
    p.add_argument("--events",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root=a.source.resolve() if a.source else None
    out=a.output.resolve()
    hub=Path(__file__).resolve().parent.parent
    if out.exists() or any(r in (out,*out.parents) for r in (root,hub) if r is not None):
        raise ValueError("new output must be outside Hub and source")
    raw,src=fetch("metadata",root)
    meta=bind(raw)
    enums=extract(raw,meta)
    with sqlite3.connect(a.events.resolve().as_uri()+"?mode=ro",uri=True) as db:
        opcodes=dict(db.execute("SELECT data,count(*) FROM argument WHERE ordinal=0 AND arg_type=0 GROUP BY data"))
        arg_types=dict(db.execute("SELECT arg_type,count(*) FROM argument GROUP BY arg_type"))
    if len(opcodes)!=867 or sum(opcodes.values())!=64741 or set(arg_types)!=set(range(6)):
        raise ValueError("pinned event index coverage mismatch")
    ranked=correlate(enums,meta["methods"],opcodes,arg_types)
    result=dict(source=src,enum_count=len(enums),enum_members=sum(len(e["members"]) for e in enums),
        decoded_enum_members=sum(m["value"] is not None for e in enums for m in e["members"]),
        enums=enums,opcode_value_count=len(opcodes),arg_types=arg_types,candidates=ranked,dispatch_verified=False)
    with out.open("x",encoding="utf-8") as f:
        json.dump(result,f)
    print(json.dumps({k:v for k,v in result.items() if k not in ("enums","source","candidates")}|
        {"candidates":[{k:v for k,v in e.items() if k!="matches"}|
          {"focus_matches":[m for m in e["matches"] if re.search("move|legend|encount|battle|poke",m["handler"],re.I)][:40]}
          for e in ranked[:12]]},sort_keys=True),flush=True)
if __name__=="__main__":
    main()
