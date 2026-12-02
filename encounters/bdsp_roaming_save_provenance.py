"""Bounded native roaming save/capture callsite and field evidence.

Direct B/BL references are decoded from pinned ARM64 text. The nearest
metadata entry is only an owner candidate, never a recovered function end.
"""
import argparse
from bisect import bisect_right
from collections import defaultdict,Counter
import hashlib
import json
from pathlib import Path
import re
import struct

from bdsp_nso_codegen import NSO,load
from bdsp_static_inventory import fetch
from bdsp_metadata_images import bind

FOCUS={32541536:"SetMovePokeData",32542000:"GetMovePokeData",32542224:"GetMovePokeData",
       47130688:"get_Enc_SV_Data",46377280:"CreateSimpleParty",
       33859216:"GetPersonalRnd",32545424:"FukkatuMvPoke",
       46654096:"EvCmdAddMovePoke",26952960:"CheckMovePokeEnc",
       38459456:"CorrectColorRndForNormal",38459808:"CorrectColorRndForRare"}
ROAM=re.compile(r"move.?poke|mv.?poke|roam",re.I)
SAVE=re.compile(r"enc.?sv.?data|encount.?save|mvpoke|movepoke|roam",re.I)
SEED=re.compile(r"personalrnd|randomseed|fakernd|faketid|colorrnd|rarernd",re.I)

def direct_refs(code,base,targets):
    if len(code)%4 or base%4:raise ValueError("unaligned ARM64 text")
    for n,(word,) in enumerate(struct.iter_unpack("<I",code)):
        opcode=word&0xfc000000
        if opcode not in (0x14000000,0x94000000):continue
        imm=word&0x03ffffff
        if imm&0x02000000:imm-=0x04000000
        site=base+4*n;target=site+4*imm
        if target in targets:
            yield dict(site=site,target=target,operation="bl" if opcode==0x94000000 else "b")

def owner_of(site,starts,targets):
    i=bisect_right(starts,site)-1
    if i<0:return None
    start=starts[i];offset=site-start
    if offset>=4096:return None
    return dict(entry=start,offset=offset,aliases=targets[start],
        function_boundary_verified=False)

def save_fields(raw,meta):
    so,ss=struct.unpack_from("<II",raw,24);strings=raw[so:so+ss]
    to,ts=struct.unpack_from("<II",raw,160);fo,fs=struct.unpack_from("<II",raw,96)
    if ts!=meta["type_count"]*92 or fs%12:raise ValueError("metadata layout drift")
    def name(i):
        if not 0<=i<len(strings):raise ValueError("string offset")
        end=strings.find(b"\0",i)
        if end<0:raise ValueError("string terminator")
        return strings[i:end].decode("utf-8")
    out=[]
    for ti in range(meta["type_count"]):
        p=to+ti*92;tn,ns=map(name,struct.unpack_from("<II",raw,p))
        first=struct.unpack_from("<i",raw,p+36)[0];count=struct.unpack_from("<H",raw,p+72)[0]
        if count and not 0<=first<=fs//12-count:raise ValueError("field range")
        fields=[]
        for ordinal,fi in enumerate(range(first,first+count)):
            ni,typ,token=struct.unpack_from("<IiI",raw,fo+fi*12)
            if token>>24!=4:raise ValueError("field token")
            fields.append(dict(name=name(ni),ordinal=ordinal,type_index=typ,token=token))
        relevant=bool(SAVE.search(tn) or any(SAVE.search(f["name"]) for f in fields))
        seed_fields=[f for f in fields if SEED.search(f["name"])]
        if relevant or seed_fields:
            out.append(dict(type_index=ti,type_name=tn,namespace=ns,
                fields=fields if relevant else seed_fields,
                selection="save_or_roaming_name" if relevant else "seed_field_name_only"))
    return out

def inspect(nso,raw,meta,mapping,prior):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    from bdsp_native_call_windows import all_method_names
    from bdsp_roaming_signature_audit import signature
    module,=mapping["candidates"]
    names=all_method_names(raw,meta)
    if set(names)!=set(range(1,module["method_count"]+1)):raise ValueError("method RID coverage")
    targets=defaultdict(list)
    for rid,m in names.items():
        ptr=nso.ptr(module["method_table_rva"]+8*(rid-1))
        if ptr:
            if not nso.in_text(ptr):raise ValueError("nontext method")
            targets[ptr].append(m)
    for rva,name in FOCUS.items():
        if not any(m["name"]==name for m in targets.get(rva,[])):
            raise ValueError("focus identity drift: "+name)
    starts=sorted(targets);text=nso.segments[0]
    focus=set(FOCUS)
    extra={rva for rva,aliases in targets.items() if any(ROAM.search(m["name"]) for m in aliases)}
    if len(extra)>200:raise ValueError("roaming method budget")
    focus|=extra
    refs=list(direct_refs(text["data"],text["rva"],focus))
    for r in refs:r["owner_candidate"]=owner_of(r["site"],starts,targets)
    owners={r["owner_candidate"]["entry"] for r in refs if r["owner_candidate"]
        and r["target"] in focus-{47130688,46377280,33859216,38459456,38459808}}
    # Preserve the full reference list, but only disassemble selected owner windows.
    selected=focus|owners
    if len(selected)>400:raise ValueError("owner window budget")
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=False;windows=[]
    for start in sorted(selected):
        i=bisect_right(starts,start)
        end=starts[i] if i<len(starts) else text["rva"]+text["size"]
        size=min(4096,end-start);code=nso.read(start,size)
        ins=list(md.disasm(code,start))
        windows.append(dict(rva=start,window_bytes=size,decoded_bytes=4*len(ins),
            sha256=hashlib.sha256(code).hexdigest(),aliases=[signature(raw,m) for m in targets[start]],
            operands=[dict(site=x.address,operation=x.mnemonic,operands=x.op_str) for x in ins],
            direct_calls=[r|dict(aliases=targets.get(r["target"],[])) for r in direct_refs(code,start,targets)],
            function_boundary_verified=False))
    fields=save_fields(raw,meta)
    registration,=prior["field_offset_candidates"]
    if registration["anchor_matches"]!=6:raise ValueError("registration evidence")
    for t in fields:
        try:
            ptr=nso.ptr(registration["field_offset_table"]+8*t["type_index"])
            count=len(t["fields"])
            if count:
                # The filtered seed-only list may skip ordinals.
                max_ord=max(f["ordinal"] for f in t["fields"])
                offsets=struct.unpack("<"+"i"*(max_ord+1),nso.read(ptr,4*(max_ord+1)))
                for f in t["fields"]:f["offset_candidate"]=offsets[f["ordinal"]]
        except (ValueError,struct.error) as exc:t["layout_error"]=str(exc)
    return dict(text_bytes=text["size"],method_entries=len(starts),focus_count=len(focus),
        reference_counts=dict(Counter(str(r["target"]) for r in refs)),references=refs,
        windows=windows,metadata_field_candidates=fields,seed_provenance_verified=False,
        save_layout_verified=False,capture_pid_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mapping",type=Path,required=True);p.add_argument("--fields",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path);g.add_argument("--public-pinned",action="store_true")
    a=p.parse_args();root=a.source.resolve() if a.source else None
    nso=NSO(load(root));nso.dynamic();raw,_=fetch("metadata",root)
    report=inspect(nso,raw,bind(raw),json.loads(a.mapping.read_text(encoding="utf-8")),
        json.loads(a.fields.read_text(encoding="utf-8")))
    with a.output.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in report.items() if k not in ("references","windows","metadata_field_candidates")}|
        {"windows":[dict(rva=w["rva"],aliases=[m["type_name"]+"."+m["name"] for m in w["aliases"]],calls=len(w["direct_calls"])) for w in report["windows"]],
         "save_types":[dict(type_name=t["type_name"],namespace=t["namespace"],fields=t["fields"]) for t in report["metadata_field_candidates"] if t["selection"]=="save_or_roaming_name"]},sort_keys=True),flush=True)
    required={(32545800,32541536),(46654428,32541536),(32541700,33859216)}
    if not required<={(r["site"],r["target"]) for r in report["references"]}:
        raise ValueError("known native roaming anchors absent")
if __name__=="__main__":main()
