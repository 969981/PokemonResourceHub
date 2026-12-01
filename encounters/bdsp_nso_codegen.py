"""Local/pinned NSO0 structural research: RELA and CodeGenModule candidate mapping."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import urllib.request
from urllib.parse import quote
from bdsp_masterdata_inventory import REPO,PIN,PREFIX
from bdsp_unity_locator import lz4

MAIN=PREFIX.split("/1/Data/")[0]+"/0/main"
SIZE=37895896
BLOB="e1f31b39c25f68478df676266fe112a4f605aee6"

def load(root):
    if root is None:
        url="https://raw.githubusercontent.com/"+REPO+"/"+PIN+"/"+quote(MAIN,safe="/")
        with urllib.request.urlopen(url,timeout=180) as f:
            raw=f.read(SIZE+1)
    else:
        p=(root/MAIN).resolve()
        if root not in p.parents:
            raise ValueError("unsafe input path")
        raw=p.read_bytes()
    if len(raw)!=SIZE or hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=BLOB:
        raise ValueError("NSO identity mismatch")
    return raw

class NSO:
    def __init__(self,raw):
        if len(raw)<256 or raw[:4]!=b"NSO0":
            raise ValueError("not NSO0")
        self.flags=struct.unpack_from("<I",raw,12)[0]
        self.segments=[]
        for i,name in enumerate(("text","rodata","data")):
            off,va,size=struct.unpack_from("<III",raw,16+i*16)
            stored=struct.unpack_from("<I",raw,96+4*i)[0]
            if off<256 or stored<=0 or off+stored>len(raw) or size>64*1024*1024:
                raise ValueError("invalid NSO segment")
            chunk=raw[off:off+stored]
            data=lz4(chunk,size) if self.flags&(1<<i) else chunk
            if len(data)!=size:
                raise ValueError("segment length mismatch")
            digest=hashlib.sha256(data).digest()
            if self.flags&(1<<(i+3)) and digest!=raw[160+i*32:192+i*32]:
                raise ValueError("NSO segment hash mismatch")
            self.segments.append(dict(name=name,rva=va,size=size,sha256=digest.hex(),data=data))
        for a,b in zip(self.segments,self.segments[1:]):
            if a["rva"]+a["size"]>b["rva"]:
                raise ValueError("overlapping memory segments")
        self.reloc={}
    def read(self,va,n):
        for s in self.segments:
            offset=va-s["rva"]
            if 0<=offset<=s["size"]-n:
                return s["data"][offset:offset+n]
        raise ValueError("RVA outside file-backed segment")
    def u64(self,va):
        return struct.unpack("<Q",self.read(va,8))[0]
    def in_text(self,va):
        t=self.segments[0]
        return va%4==0 and t["rva"]<=va<t["rva"]+t["size"] and va!=0
    def ptr(self,va):
        return self.reloc.get(va,self.u64(va))
    def dynamic(self):
        base=self.segments[0]["rva"]
        mod=base+struct.unpack("<I",self.read(base+4,4))[0]
        if self.read(mod,4)!=b"MOD0":
            raise ValueError("MOD0 missing")
        dyn=mod+struct.unpack("<i",self.read(mod+4,4))[0]
        tags={}
        for n in range(4096):
            tag,value=struct.unpack("<qQ",self.read(dyn+n*16,16))
            if tag==0:
                break
            tags[tag]=value
        else:
            raise ValueError("unterminated dynamic table")
        if 7 not in tags or 8 not in tags or tags.get(9,24)!=24 or tags[8]%24:
            raise ValueError("unsupported RELA layout")
        counts=Counter()
        for pos in range(tags[7],tags[7]+tags[8],24):
            dst,info,add=struct.unpack("<QQq",self.read(pos,24))
            kind=info&0xffffffff
            counts[kind]+=1
            if kind==1027 and info>>32==0:
                if dst in self.reloc:
                    raise ValueError("duplicate relative relocation")
                self.reloc[dst]=add
        return dict(mod0=mod,dynamic=dyn,rela_count=sum(counts.values()),relocation_types=dict(counts),relative_count=len(self.reloc))

def locate(nso,metadata):
    focus={"EvCmdAddMovePoke","CheckMovePokeEnc","MovePoke_NextZone","GetLegendPokeEncountInfo","GetFieldEncountTableLegendPoke"}
    methods=[m for m in metadata["methods"] if m["image"]=="Assembly-CSharp.dll"]
    if not methods:
        raise ValueError("Assembly-CSharp methods missing")
    needle=b"Assembly-CSharp.dll\0"
    names=set()
    for s in nso.segments[1:]:
        off=0
        while True:
            off=s["data"].find(needle,off)
            if off<0:
                break
            if off==0 or s["data"][off-1]==0:
                names.add(s["rva"]+off)
            off+=len(needle)
    refs={dst for dst,add in nso.reloc.items() if add in names}
    for s in nso.segments[1:]:
        for addr in names:
            needleptr=struct.pack("<Q",addr)
            off=0
            while True:
                off=s["data"].find(needleptr,off)
                if off<0:
                    break
                if off%8==0:
                    refs.add(s["rva"]+off)
                off+=8
    candidates=[]
    for addr in sorted(refs):
        try:
            count=nso.u64(addr+8)
            table=nso.ptr(addr+16)
            if not max(m["method_rid"] for m in methods)<=count<=100000:
                continue
            # Entire pointer table must be file-backed. Null entries are allowed.
            nso.read(table,count*8)
            values=[nso.ptr(table+8*i) for i in range(count)]
            invalid=sum(v!=0 and not nso.in_text(v) for v in values)
            if invalid:
                continue
            rows=[dict(method_index=m["method_index"],name=m["name"],type_name=m["type_name"],
                       token=m["token"],rid=m["method_rid"],rva=values[m["method_rid"]-1]) for m in methods]
            if any(not nso.in_text(m["rva"]) for m in rows if m["name"] in focus):
                continue
            candidates.append(dict(module_rva=addr,method_table_rva=table,method_count=count,
                nonnull=sum(v!=0 for v in values),selected_methods=rows))
        except (ValueError,struct.error):
            continue
    return dict(name_rvas=sorted(names),name_pointer_refs=len(refs),candidates=candidates,
                unique_structural_candidate=len(candidates)==1,runtime_verified=False,
                native_callgraph_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path)
    g.add_argument("--public-pinned",action="store_true")
    p.add_argument("--metadata",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root=a.source.resolve() if a.source else None
    out=a.output.resolve()
    hub=Path(__file__).resolve().parent.parent
    if any(r in (out,*out.parents) for r in (hub,root) if r is not None):
        raise ValueError("output must be outside Hub and source")
    nso=NSO(load(root))
    report=dict(source=dict(commit=PIN,path=MAIN,git_blob=BLOB,bytes=SIZE),
        segments=[{k:v for k,v in s.items() if k!="data"} for s in nso.segments])
    try:
        report["dynamic"]=nso.dynamic()
        report.update(locate(nso,json.loads(a.metadata.read_text(encoding="utf-8"))))
    except (ValueError,struct.error) as exc:
        report["mapping_error"]=str(exc)
    with out.open("x",encoding="utf-8") as f:
        json.dump(report,f)
    focus={"EvCmdAddMovePoke","CheckMovePokeEnc","MovePoke_NextZone","GetLegendPokeEncountInfo","GetFieldEncountTableLegendPoke"}
    summary={k:v for k,v in report.items() if k!="candidates"}
    summary["candidates"]=[{k:v for k,v in c.items() if k!="selected_methods"}|
        {"selected_count":len(c["selected_methods"]),"focus":[m for m in c["selected_methods"] if m["name"] in focus]} for c in report.get("candidates",[])]
    print(json.dumps(summary,sort_keys=True),flush=True)
if __name__=="__main__":
    main()
