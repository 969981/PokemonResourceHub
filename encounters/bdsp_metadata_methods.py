"""BDSP v24 metadata definitions: validate layouts against all type/method ownership ranges."""
import argparse
import json
from pathlib import Path
import struct
from bdsp_static_inventory import fetch, metadata_inventory, categories

# Layouts from IL2CPP v24 family: type stride, method stride, parameter stride,
# type fieldStart offset, type method-count offset.
LAYOUTS={"24.0":(104,56,16,48,80),"24.1":(100,52,12,44,76),"24.2+":(92,32,12,36,68)}

def parse(raw):
    info=metadata_inventory(raw)
    if info["version"]!=24:
        raise ValueError("expected metadata v24")
    so,ss=info["string_offset"],info["string_bytes"]
    strings=raw[so:so+ss]
    def u(off):
        return struct.unpack_from("<I",raw,off)[0]
    def i(off):
        return struct.unpack_from("<i",raw,off)[0]
    def h(off):
        return struct.unpack_from("<H",raw,off)[0]
    def name(index):
        if not 0<=index<len(strings):
            raise ValueError("string index out of bounds")
        end=strings.find(b"\0",index)
        if end<0:
            raise ValueError("unterminated name")
        return strings[index:end].decode("utf-8")
    def table(header,stride):
        off,size=struct.unpack_from("<II",raw,header)
        if off<32 or size%stride or off+size>len(raw) or not size:
            raise ValueError("definition table bounds or stride")
        return off,size//stride
    def layout(label,sizes):
        ts,ms,ps,fs,cs=sizes
        to,nt=table(160,ts)
        mo,nm=table(48,ms)
        po,np=table(88,ps)
        owners=[None]*nm
        types=[]
        for ti in range(nt):
            p=to+ti*ts
            n,ns=name(u(p)),name(u(p+4))
            start,count=i(p+fs+4),h(p+cs)
            token=u(p+ts-4)
            if not n or token>>24!=2 or (count and not 0<=start<=nm-count):
                raise ValueError("invalid type definition")
            types.append((ns,n,token))
            if count:
                for mi in range(start,start+count):
                    if owners[mi] is not None:
                        raise ValueError("overlapping method owner range")
                    owners[mi]=ti
        if any(x is None for x in owners):
            raise ValueError("unowned method definition")
        hits=[]
        for mi in range(nm):
            p=mo+mi*ms
            n,ti,ret,first=name(u(p)),i(p+4),i(p+8),i(p+12)
            token,argc=u(p+ms-12),h(p+ms-2)
            if not n or ti!=owners[mi] or token>>24!=6 or (argc and not 0<=first<=np-argc):
                raise ValueError("invalid method owner/token/parameter range")
            ns,tn,tt=types[ti]
            tags=sorted(set(categories(n)+categories(tn)))
            if not tags and not n.startswith("EvCmd"):
                continue
            params=[]
            for k in range(argc):
                q=po+(first+k)*ps
                params.append(dict(index=first+k,name=name(u(q)),token=u(q+4),type_index=i(q+ps-4)))
            hits.append(dict(method_index=mi,offset=p,name=n,declaring_type_index=ti,namespace=ns,type_name=tn,
                             type_token=tt,token=token,return_type_index=ret,parameters=params,
                             categories=tags,flags=h(p+ms-8)))
        return dict(layout=label,type_count=nt,method_count=nm,parameter_count=np,methods=hits)
    valid=[]
    errors={}
    for label,sizes in LAYOUTS.items():
        try:
            valid.append(layout(label,sizes))
        except (ValueError,UnicodeError,struct.error) as exc:
            errors[label]=str(exc)
    if len(valid)!=1:
        raise ValueError("metadata layout not uniquely validated: "+repr(errors))
    return valid[0]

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
        raise ValueError("output must be outside source and Hub")
    raw,source=fetch("metadata",root)
    result=parse(raw)
    result.update(source=source,runtime_verified=False,native_address_verified=False)
    with out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
    selected=[dict(type=x["namespace"]+"."+x["type_name"],name=x["name"],index=x["method_index"],token=hex(x["token"]),params=x["parameters"]) for x in result["methods"] if x["categories"]]
    print(json.dumps({k:v for k,v in result.items() if k not in ("source","methods")}|{"selected_methods":len(result["methods"]),"categorized_methods":len(selected),"candidates":selected[:150]},sort_keys=True),flush=True)

if __name__=="__main__":
    main()
