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
       46389568:"CreateFixPokeParam",
       33859216:"GetPersonalRnd",32545424:"FukkatuMvPoke",
       46654096:"EvCmdAddMovePoke",26952960:"CheckMovePokeEnc",
       38459456:"CorrectColorRndForNormal",38459808:"CorrectColorRndForRare",
       38460640:"CorrectColorRndForRareType",33859264:"SetRare",33859568:"SetNotRare"}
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
    capture_roots={38460640,33859264,33859568}
    capture_first=[r for r in refs if r["target"] in capture_roots]
    first_entries={r["owner_candidate"]["entry"] for r in capture_first if r["owner_candidate"]}
    if len(first_entries)>128:raise ValueError("capture first-hop budget")
    capture_second=list(direct_refs(text["data"],text["rva"],first_entries-capture_roots))
    for r in capture_second:r["owner_candidate"]=owner_of(r["site"],starts,targets)
    second_entries={r["owner_candidate"]["entry"] for r in capture_second if r["owner_candidate"]}
    # Bound reverse expansion; retain all refs even if their windows are not decoded.
    capture_windows=first_entries|{e for e in second_entries if any(
        re.search(r"capture|catch|rare|color|trainer|owner|battle|id",m["name"],re.I)
        for m in targets[e])}
    if len(capture_windows)>256:raise ValueError("capture window budget")
    identity_roots={33859168,33859248,33858976,33859872,38460352}
    identity_refs=list(direct_refs(text["data"],text["rva"],identity_roots))
    for r in identity_refs:r["owner_candidate"]=owner_of(r["site"],starts,targets)
    # Decode identity writers and callers with explicit capture/trainer semantics;
    # preserve all direct refs for later review, including unmatched names.
    identity_owners={r["owner_candidate"]["entry"] for r in identity_refs if r["owner_candidate"]
        and any(re.search(r"capture|catch|trainer|owner|parent|battle|setmy|changeid",m["name"],re.I)
            for m in r["owner_candidate"]["aliases"])}
    status_root=45796768
    status_refs=list(direct_refs(text["data"],text["rva"],{status_root}))
    for r in status_refs:r["owner_candidate"]=owner_of(r["site"],starts,targets)
    status_owners={r["owner_candidate"]["entry"] for r in status_refs if r["owner_candidate"]}
    if len(status_owners)>64:raise ValueError("SetMyStatus caller budget")
    capture_root=45796112
    capture_refs=list(direct_refs(text["data"],text["rva"],{capture_root}))
    for r in capture_refs:r["owner_candidate"]=owner_of(r["site"],starts,targets)
    capture_entries={r["owner_candidate"]["entry"] for r in capture_refs if r["owner_candidate"]}
    capture_upstream=list(direct_refs(text["data"],text["rva"],capture_entries-{capture_root}))
    for r in capture_upstream:r["owner_candidate"]=owner_of(r["site"],starts,targets)
    capture_upstream_entries={r["owner_candidate"]["entry"] for r in capture_upstream if r["owner_candidate"]
        and any(re.search(r"capture|catch|battle|result|poke",m["name"],re.I) or m["name"]=="MoveNext"
                for m in r["owner_candidate"]["aliases"])}
    if len(capture_entries|capture_upstream_entries)>128:raise ValueError("capture upstream budget")
    random_roots={26840240:"RandomValue",26866704:"RandomRange"}
    for rva,name in random_roots.items():
        if not any(m["name"]==name and m["type_name"]=="RandomGroupWork" for m in targets.get(rva,[])):
            raise ValueError("random helper identity drift: "+name)
    random_callees={r["target"] for root in random_roots
        for r in direct_refs(nso.read(root,min(4096,starts[bisect_right(starts,root)]-root)),root,targets)}
    if len(random_callees)>64:raise ValueError("random helper callee budget")
    selected=focus|owners|capture_windows|identity_roots|identity_owners|status_owners|capture_entries|capture_upstream_entries|{status_root,capture_root,38460176,33890768,33902912,33896384,38405008,47141728}|set(random_roots)|random_callees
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
    random_entry=40452576
    # Resolve the common tail target independently of Assembly-CSharp.
    helper_windows={w["rva"]:w for w in windows}
    for root,site in ((26840240,26840252),(26866704,26866708)):
        instruction,=[i for i in helper_windows[root]["operands"] if i["site"]==site]
        if instruction["operation"]!="b" or int(instruction["operands"][1:],0)!=random_entry:
            raise ValueError("random common tail target drift")
    if not nso.in_text(random_entry):raise ValueError("random entry outside text")
    code=nso.read(random_entry,256)
    random_entry_evidence=dict(rva=random_entry,window_bytes=len(code),
        sha256=hashlib.sha256(code).hexdigest(),operands=[
            dict(site=x.address,operation=x.mnemonic,operands=x.op_str)
            for x in md.disasm(code,random_entry)],function_boundary_verified=False)
    # Search UnityEngine.CoreModule's actual CodeGenModule by relocated name
    # pointer, then check RID count against the metadata image and exact entry.
    from bdsp_native_call_windows import all_method_names
    image_name="UnityEngine.CoreModule.dll"
    image_rows=[i for i in meta["images"] if i["name"]==image_name]
    candidates=[]
    if image_rows:
        so,ss=struct.unpack_from("<II",raw,24);strings=raw[so:so+ss]
        to,ts=struct.unpack_from("<II",raw,160);mo,ms=struct.unpack_from("<II",raw,48)
        im=image_rows[0];names_by_rid={}
        def sname(index):
            if not 0<=index<len(strings):raise ValueError("module method name index")
            end=strings.find(b"\0",index)
            if end<0:raise ValueError("module method name terminator")
            return strings[index:end].decode("utf-8")
        for ti in range(im["type_start"],im["type_start"]+im["type_count"]):
            p=to+92*ti
            tn,ns=map(sname,struct.unpack_from("<II",raw,p))
            start=struct.unpack_from("<i",raw,p+40)[0];count=struct.unpack_from("<H",raw,p+68)[0]
            for mi in range(start,start+count):
                q=mo+32*mi
                ni,owner=struct.unpack_from("<Ii",raw,q)
                token=struct.unpack_from("<I",raw,q+20)[0]
                if owner!=ti or token>>24!=6:raise ValueError("module metadata ownership")
                names_by_rid[token&0xffffff]=dict(index=mi,token=token,name=sname(ni),type_name=tn,namespace=ns)
        needle=image_name.encode()+b"\0";name_rvas=set()
        for seg in nso.segments[1:]:
            start=0
            while True:
                off=seg["data"].find(needle,start)
                if off<0:break
                name_rvas.add(seg["rva"]+off);start=off+len(needle)
        for addr,addend in sorted(nso.reloc.items()):
            if addend not in name_rvas:continue
            try:
                count=nso.u64(addr+8);table=nso.ptr(addr+16)
                if set(names_by_rid)!=set(range(1,count+1)) or not 0<count<=100000:continue
                nso.read(table,count*8)
                entries=[nso.ptr(table+8*i) for i in range(count)]
                if any(v and not nso.in_text(v) for v in entries):continue
                aliases=[names_by_rid[i] for i,v in enumerate(entries,1) if v==random_entry]
                candidates.append(dict(module_rva=addr,method_table_rva=table,method_count=count,
                    exact_entry_aliases=aliases))
            except (ValueError,struct.error):continue
    random_entry_evidence["module_candidates"]=candidates
    random_entry_evidence["exact_metadata_identity_verified"]=len(candidates)==1 and bool(candidates[0]["exact_entry_aliases"])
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
        save_layout_verified=False,capture_pid_verified=False,
        fix_parameter_chain=fix_parameter_chain(windows),
        capture_color_chain=dict(roots=sorted(capture_roots),first_hop=capture_first,
            second_hop=capture_second,decoded_owner_entries=sorted(capture_windows),
            metadata_identity_candidates=[
                dict(rva=e,aliases=aliases) for e,aliases in sorted(targets.items())
                if any(m["type_name"] in ("CoreParam","PokemonParam","CalcTool")
                    and re.search(r"^(Get|Set|Change|Correct|Update|Is).*(ID|Rare|Color|Trainer|Owner|Parent)",m["name"],re.I)
                    for m in aliases)],
            runtime_capture_verified=False),
        identity_write_chain=dict(roots=sorted(identity_roots),references=identity_refs,
            decoded_owners=sorted(identity_owners),runtime_capture_verified=False),
        status_chain=verify_status_chain(windows,status_refs),
        capture_entry_chain=verify_capture_entry(windows,capture_refs,capture_upstream),
        capture_coroutine=coroutine_evidence(raw,meta,windows,capture_upstream),
        random_helper_roots=sorted(random_roots),random_helper_callees=sorted(random_callees),
        random_common_entry=random_entry_evidence,
        random_value_interval_verified=False)

def nested_type_chain(raw,method_index,type_count):
    """Resolve compiler-generated types through the metadata nested-index table."""
    so,ss=struct.unpack_from("<II",raw,24);strings=raw[so:so+ss]
    to,ts=struct.unpack_from("<II",raw,160)
    mo,ms=struct.unpack_from("<II",raw,48)
    no,ns=struct.unpack_from("<II",raw,128)
    if ts!=type_count*92 or ns%4 or no+ns>len(raw) or not 0<=method_index<ms//32:
        raise ValueError("nested metadata layout")
    owner=struct.unpack_from("<i",raw,mo+32*method_index+4)[0]
    parents={}
    for ti in range(type_count):
        p=to+92*ti
        start=struct.unpack_from("<i",raw,p+52)[0]
        count=struct.unpack_from("<H",raw,p+76)[0]
        if not count:continue
        if not 0<=start<=ns//4-count:raise ValueError("nested type range")
        for i in range(start,start+count):
            child=struct.unpack_from("<i",raw,no+4*i)[0]
            if not 0<=child<type_count or child==ti or child in parents:
                raise ValueError("invalid nested type ownership")
            parents[child]=ti
    def name(i):
        if not 0<=i<len(strings):raise ValueError("type name range")
        end=strings.find(b"\0",i)
        if end<0:raise ValueError("type name terminator")
        return strings[i:end].decode("utf-8")
    chain=[]
    while True:
        if not 0<=owner<type_count or any(t["type_index"]==owner for t in chain):
            raise ValueError("nested type cycle")
        p=to+92*owner
        n,namespace=struct.unpack_from("<II",raw,p)
        chain.append(dict(type_index=owner,name=name(n),namespace=name(namespace)))
        if owner not in parents:break
        owner=parents[owner]
    return chain

def coroutine_evidence(raw,meta,windows,upstream):
    w,=[w for w in windows if w["rva"]==25682320]
    sig,=[s for s in w["aliases"] if s["name"]=="MoveNext" and s["type_name"]=="<FinalizeCoroutine>d__34"]
    chain=nested_type_chain(raw,sig["index"],meta["type_count"])
    if len(chain)<2 or chain[0]["name"]!=sig["type_name"]:
        raise ValueError("coroutine nested type identity mismatch")
    site=25684448
    refs=[r for r in upstream if r["site"]==site and r["target"]==45797168]
    if len(refs)!=1 or not any(r["site"]==site and r["target"]==45797168 for r in w["direct_calls"]):
        raise ValueError("coroutine capture call anchor missing")
    if [(t["name"],t["namespace"]) for t in chain]!=[("<FinalizeCoroutine>d__34",""),("BattleProc","Dpr.Battle.Logic")]:
        raise ValueError("BattleProc declaring type drift")
    if w["sha256"]!="46d55576a51309ab9f4720c0964961ea32f0d787d3fd623f4b20c5c35a14c64d":
        raise ValueError("BattleProc original window identity drift")
    calls={r["site"]:r["target"] for r in w["direct_calls"]}
    expected={25682980:46383280,25684360:47122336,25684404:47122336,
        25684416:47066400,25684428:47114832,25684448:45797168,
        25684456:47122336,25684468:24638576}
    if any(calls.get(k)!=v for k,v in expected.items()):
        raise ValueError("BattleProc capture call drift")
    operands={r["site"]:(r["operation"],r["operands"]) for r in w["operands"]}
    expected_ops={25684364:("cbz","x0, #0x187e6b4"),25684408:("mov","x20, x0"),
        25684420:("mov","x21, x0"),25684432:("mov","w2, w0"),
        25684436:("mov","x0, x20"),25684440:("mov","x1, x21"),
        25684444:("mov","x3, xzr")}
    if any(operands.get(k)!=v for k,v in expected_ops.items()):
        raise ValueError("BattleProc capture dataflow drift")
    return dict(signature=sig,declaring_type_chain=chain,window_sha256=w["sha256"],
        capture_dataflow_static_verified=True,call_anchors=len(expected),operand_anchors=len(expected_ops),
        window_bytes=w["window_bytes"],capture_call_site=site,
        call_context=[r for r in w["operands"] if site-128<=r["site"]<=site+64],
        direct_calls=w["direct_calls"],roaming_capture_runtime_verified=False)

def verify_capture_entry(windows,refs,upstream):
    w,=[w for w in windows if w["rva"]==45796112]
    if w["sha256"]!="cd73c6ed5b51887c3fe20362fa1f9aeb2aa11b841cb600ba0bcae3213c44b303":
        raise ValueError("SetFromCapture identity drift")
    sig,=[a for a in w["aliases"] if a["name"]=="SetFromCapture"]
    if [p["name"] for p in sig["parameters"]]!=["pParam","pMystatus","placeNo"]:
        raise ValueError("SetFromCapture signature drift")
    calls={r["site"]:r["target"] for r in w["direct_calls"]}
    expected={45796152:33854320,45796220:33861088,45796240:33861088,
        45796264:33861088,45796284:33861088,45796300:45796544,
        45796312:45796768,45796324:33832496,45796344:33861088,
        45796440:33863712,45796452:33863728,45796476:33863744}
    if any(calls.get(k)!=v for k,v in expected.items()):
        raise ValueError("SetFromCapture call drift")
    ops={r["site"]:(r["operation"],r["operands"]) for r in w["operands"]}
    anchors={45796132:("mov","w22, w2"),45796136:("mov","x21, x1"),
        45796148:("mov","x19, x0"),45796304:("mov","x0, x19"),45796308:("mov","x1, x21")}
    if any(ops.get(k)!=v for k,v in anchors.items()):
        raise ValueError("SetFromCapture argument drift")
    return dict(signature=sig,window_sha256=w["sha256"],call_anchors=len(expected),
        operand_anchors=len(anchors),capture_identity_static_verified=True,
        reverse_refs=refs,upstream_refs=upstream,roaming_capture_runtime_verified=False)

def verify_status_chain(windows,refs):
    w,=[w for w in windows if w["rva"]==45796768]
    if w["sha256"]!="5630b7ac3eadcfcfb225f427f20f20f170e20df01b697f2a9d4d2938f5772a07":
        raise ValueError("SetMyStatus window identity drift")
    sig,=[a for a in w["aliases"] if a["name"]=="SetMyStatus"]
    if [p["name"] for p in sig["parameters"]]!=["pParam","pMystatus"]:
        raise ValueError("SetMyStatus signature drift")
    expected_calls={45796820:33868048,45796836:33858976,45796860:33859248,
        45796872:33858976,45796896:33859872,45796912:33860608,
        45796928:33860640,45796964:33868128}
    calls={r["site"]:r["target"] for r in w["direct_calls"]}
    if any(calls.get(k)!=v for k,v in expected_calls.items()):
        raise ValueError("SetMyStatus call sequence drift")
    anchors={45796808:("ldr","x21, [x1]"),45796812:("ldr","w24, [x1, #8]"),
        45796840:("mov","w23, w0"),45796844:("and","w25, w0, #0xff"),
        45796852:("mov","w1, w24"),45796876:("cmp","w25, w0, uxtb"),
        45796880:("b.eq","#0x2bace24"),45796888:("mov","w1, w23")}
    ins={r["site"]:(r["operation"],r["operands"]) for r in w["operands"]}
    if any(ins.get(k)!=v for k,v in anchors.items()):
        raise ValueError("SetMyStatus identity operand drift")
    return dict(signature=sig,window_sha256=w["sha256"],call_anchors=len(expected_calls),
        operand_anchors=len(anchors),old_type_preservation_static_verified=True,
        reverse_refs=refs,runtime_capture_verified=False)

def fix_parameter_chain(windows):
    """Require exact caller anchors; report original callee stores and signatures."""
    by={w["rva"]:w for w in windows}
    root=by[46389568]
    signature,=[a for a in root["aliases"] if a["name"]=="CreateFixPokeParam" and a["type_name"]=="EncountTools"]
    if not signature["is_static"] or len(signature["parameters"])<8:
        raise ValueError("CreateFixPokeParam signature drift")
    callers=[]
    for entry,setup,read,seed,guarantee,call,buf,load in (
        (24761616,24763656,24763672,24764140,24764204,24764208,"x1, sp, #0xd0","x28, [sp, #0xd4]"),
        (24786208,24787496,24787512,24787688,24787748,24787752,"x1, x29, #0xa0","x28, [x29, #-0x9c]")):
        window=by[entry];instructions={r["site"]:r for r in window["operands"]}
        checks=[(setup, "add" if entry==24761616 else "sub",buf),
            (seed,"ldur",load),(call-8,"mov","x6, x28"),(guarantee,"mov","w7, #3"),
            (call-20 if entry==24761616 else call-24,"mov","w2, w27"),
            (call-12,"mov","w5, w26"),
            (seed-8,"ldr" if entry==24761616 else "ldur","w27, [sp, #0xe0]" if entry==24761616 else "w27, [x29, #-0x90]"),
            (seed-12,"ldr" if entry==24761616 else "ldur","w26, [sp, #0xe8]" if entry==24761616 else "w26, [x29, #-0x88]")]
        for site,op,args in checks:
            row=instructions.get(site,{})
            if (row.get("operation"),row.get("operands"))!=(op,args):
                raise ValueError("roaming seed caller anchor drift")
        refs={(r["site"],r["target"]) for r in window["direct_calls"]}
        if not {(read,32542224),(call,46389568)}<=refs:
            raise ValueError("roaming caller call target drift")
        callers.append(dict(owner=entry,read_site=read,seed_load_site=seed,seed_record_offset=4,
            seed_width=8,seed_argument_ordinal=6,hp_record_offset=16,hp_argument_ordinal=2,
            status_record_offset=24,status_argument_ordinal=5,constant_argument_ordinal=7,
            constant_value=3,call_site=call,anchors=[instructions[s] for s,_,_ in checks]))
    stores=[r for r in root["operands"] if r["operation"].startswith(("str","stur","stp"))]
    return dict(signature=signature,callers=callers,callee_rva=root["rva"],
        callee_window_sha256=root["sha256"],callee_window_bytes=root["window_bytes"],
        callee_stores=stores,callee_calls=root["direct_calls"],
        caller_argument_anchors_verified=True,callee_seed_forwarding_verified=False,
        full_generator_verified=False)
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
    from bdsp_roaming_caller_traits import verify_anchors
    report["caller_traits"]=verify_anchors(report)
    with a.output.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in report.items() if k not in ("references","windows","metadata_field_candidates")}|
        {"windows":[dict(rva=w["rva"],aliases=[m["type_name"]+"."+m["name"] for m in w["aliases"]],calls=len(w["direct_calls"])) for w in report["windows"]],
         "save_types":[dict(type_name=t["type_name"],namespace=t["namespace"],fields=t["fields"]) for t in report["metadata_field_candidates"] if t["selection"]=="save_or_roaming_name"]},sort_keys=True),flush=True)
    required={(32545800,32541536),(46654428,32541536),(32541700,33859216),
        (24764208,46389568),(24787752,46389568)}
    if not required<={(r["site"],r["target"]) for r in report["references"]}:
        raise ValueError("known native roaming anchors absent")
if __name__=="__main__":main()
