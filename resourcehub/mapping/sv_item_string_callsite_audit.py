"""Attribute pinned SV String getter call sites; nearby strings are NOT proven arguments."""
import argparse,bisect,hashlib,json,re,struct,subprocess,sys
from pathlib import Path
from collections import Counter
from resourcehub.mapping.sv_item_selector_audit import REV,BIAS,write
GETTERS={0x00cee868,0x0260d06c}
PATH_BUILDERS={0x01159bb0,0x01157e38,0x01156fb0}
CALL=re.compile(r"\bFUN_([0-9a-f]{8})\s*\(",re.I)
def run(upstream,game,prior,out):
    if subprocess.check_output(["git","-C",str(upstream),"rev-parse","HEAD"],text=True).strip()!=REV:raise ValueError("upstream revision")
    sys.path.insert(0,str(upstream))
    from scripts.resource_pipeline.SVNativeImageSelectorAudit import HASHES,segments,adr_target,add_target
    from scripts.resource_pipeline.SVNativeImageSelectorFocus import branch,locate
    base=upstream/"Unpack/4.0.0/exefs"/game
    data=(base/(game+".elf")).read_bytes()
    if hashlib.sha256(data).hexdigest()!=HASHES[game]:raise ValueError("ELF hash")
    if json.loads((prior/"summary.json").read_text())["elf_sha256"]!=HASHES[game]:raise ValueError("prior ELF mismatch")
    segs=list(segments(data));croot=base/"ghidra12.2/c"
    entries=sorted(int(p.stem,16) for p in croot.glob("*.c") if re.fullmatch(r"[0-9a-fA-F]{8}",p.stem))
    if len(entries)<90000:raise ValueError("incomplete C inventory")
    def owner(pc):
        i=bisect.bisect_right(entries,pc)-1
        return entries[i] if i>=0 else None
    def word(va):return struct.unpack_from("<I",data,locate(segs,va-BIAS,4))[0]
    def cstring(va):
        rva=va-BIAS
        for s in segs:
            if s["va"]<=rva<s["va"]+s["size"] and not s["flags"]&1:
                off=s["offset"]+rva-s["va"]
                end=data.find(b"\0",off,min(off+256,s["offset"]+s["size"]))
                if end<0:return None
                raw=data[off:end]
                return raw.decode("ascii") if raw and all(32<=b<=126 for b in raw) else None
        return None
    prior_rows=[json.loads(l) for l in (prior/"string-getter-and-wrapper-xrefs.jsonl").read_text().splitlines()]
    sites=[r for r in prior_rows if int(r["target"],16) in GETTERS]
    if len(sites)!=50 or len({r["pc"] for r in sites})!=50:raise ValueError("unexpected getter reference count")
    reports=[];windows=[];nearby=[]
    for r in sites:
        pc=int(r["pc"],16);target=int(r["target"],16)
        b=branch(word(pc),pc-BIAS)
        if not b or b[0]+BIAS!=target or b[1]!=r["kind"]:raise ValueError("raw call mismatch")
        fn=owner(pc);cpath=croot/f"{fn:08x}.c" if fn is not None else None
        raw=cpath.read_bytes() if cpath and cpath.is_file() else b""
        src=raw.decode("utf-8",errors="replace");ls=src.splitlines()
        hit=[i for i,l in enumerate(ls,1) if re.search(rf"\bFUN_{target:08x}\s*\(",l,re.I)]
        calls={int(m.group(1),16) for m in CALL.finditer(src)}-{fn}
        snippets=[]
        for i in hit:
            snippets.append({"call_line":i,"context":[{"line":j,"text":ls[j-1].strip()[:240]} for j in range(max(1,i-10),min(len(ls),i+10)+1)]})
        reports.append({"pc":hex(pc),"target":hex(target),"kind":b[1],"caller_nearest":hex(fn) if fn is not None else None,"c_sha256":hashlib.sha256(raw).hexdigest() if raw else None,"c_call_corroborated":bool(hit),"contexts":snippets,"same_function_path_builder_calls":[hex(x) for x in sorted(calls&PATH_BUILDERS)],"same_function_item_lookup":0x018dc090 in calls,"status":"CALL_TARGET_VERIFIED_CALLER_BOUNDARY_CANDIDATE"})
        for va in range(pc-0x90,pc+0x64,4):
            w=word(va);edge=branch(w,va-BIAS)
            windows.append({"call_pc":hex(pc),"pc":hex(va),"word":f"{w:08x}","branch_target":hex(edge[0]+BIAS) if edge else None,"kind":edge[1] if edge else None})
            a=adr_target(w,va-BIAS)
            if not a:continue
            addr=a[0] if not a[2] else add_target(word(va+4),a[0],a[1])
            if addr is None:continue
            name=cstring(addr+BIAS)
            if name:nearby.append({"call_pc":hex(pc),"pc":hex(va),"string_address":hex(addr+BIAS),"text":name,"status":"NEARBY_ADDRESS_NOT_ARGUMENT_PROOF"})
    out.mkdir(parents=True,exist_ok=False)
    write(out/"string-getter-callsite-attribution.jsonl",reports)
    write(out/"string-getter-callsite-windows.jsonl",windows)
    write(out/"string-getter-nearby-fields.jsonl",nearby)
    summary={"game":game,"elf_sha256":HASHES[game],"sites":len(reports),"c_call_corroborated":sum(r["c_call_corroborated"] for r in reports),"distinct_nearest_entries":len({r["caller_nearest"] for r in reports}),"raw_words":len(windows),"nearby_string_records":len(nearby),"nearby_string_counts":dict(Counter(r["text"] for r in nearby)),"same_function_item_lookup_sites":sum(r["same_function_item_lookup"] for r in reports),"same_function_path_builder_sites":sum(bool(r["same_function_path_builder_calls"]) for r in reports),"iconname_getter_confirmed":False,"promoted":0}
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2),flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--upstream",type=Path,required=True);p.add_argument("--game",choices=("scarlet_main","violet_main"),required=True);p.add_argument("--prior",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.upstream.resolve(),a.game,a.prior,a.out)
if __name__=="__main__":main()
