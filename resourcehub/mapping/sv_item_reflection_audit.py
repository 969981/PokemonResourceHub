"""Trace ItemData record consumers and generic BFBS String field access candidates."""
import argparse,hashlib,json,re,struct,sys
from collections import defaultdict,Counter
from pathlib import Path
from resourcehub.mapping.sv_item_selector_audit import REV,BIAS,CALL,write

LOOKUP=0x018dc090
CORE={LOOKUP,0x00e90ee0,0x00efa07c,0x01a566bc,0x021133fc,0x02113570,0x021136e4}
UNKNOWN=(0x018dbc3c,0x019f8358)
# Ghidra can print char 13 in several forms. 0xd alone is noisy: retain only
# reflection context and never infer a String getter from this token alone.
TYPE13=re.compile(r"'(?:\\r|\\x0[dD]|\\015)'|(?:==|!=)\s*(?:0x[dD]|13)\b")
SCHEMA=re.compile(r"PTR_LAB_047d5600|PTR_DAT_047d5608",re.I)
STRINGS=re.compile(r"IconName|icon_item|item_dummy|ItemIcon|item_%[0-9]*[du]",re.I)
REFLECTION=re.compile(r"bsearch\s*\(")
def classify(src):
    return {"reflection":bool(REFLECTION.search(src) and SCHEMA.search(src)),
            "string_type13":bool(TYPE13.search(src)),
            "icon_anchor":bool(STRINGS.search(src)),
            "lookup_call":bool(re.search(r"\bFUN_018dc090\s*\(",src,re.I))}
def run(upstream,game,prior,out):
    import subprocess
    if subprocess.check_output(["git","-C",str(upstream),"rev-parse","HEAD"],text=True).strip()!=REV:raise ValueError("upstream revision")
    sys.path.insert(0,str(upstream))
    from scripts.resource_pipeline.SVNativeImageSelectorAudit import HASHES,segments
    from scripts.resource_pipeline.SVNativeImageSelectorFocus import branch,locate
    base=upstream/"Unpack/4.0.0/exefs"/game
    data=(base/(game+".elf")).read_bytes()
    if hashlib.sha256(data).hexdigest()!=HASHES[game]:raise ValueError("ELF hash")
    segs=list(segments(data));croot=base/"ghidra12.2/c"
    previous=json.loads((prior/"summary.json").read_text())
    if previous["elf_sha256"]!=HASHES[game]:raise ValueError("prior ELF mismatch")
    callers=defaultdict(set);calls_by={};candidates={};inventory=0
    for p in sorted(croot.glob("*.c")):
        if not re.fullmatch(r"[0-9a-fA-F]{8}",p.stem):continue
        inventory+=1;fn=int(p.stem,16);raw=p.read_bytes();src=raw.decode("utf-8",errors="replace")
        calls={int(m.group(1),16) for m in CALL.finditer(src)}-{fn}
        calls_by[fn]=calls
        for callee in calls:callers[callee].add(fn)
        tags=classify(src)
        if fn in CORE or tags["icon_anchor"] or (tags["reflection"] and tags["string_type13"]):
            lines=src.splitlines()
            hit=[i for i,l in enumerate(lines,1) if TYPE13.search(l) or SCHEMA.search(l) or STRINGS.search(l) or REFLECTION.search(l)]
            candidates[fn]={"function":f"{fn:08x}","c_sha256":hashlib.sha256(raw).hexdigest(),"tags":tags,"calls":[f"{x:08x}" for x in sorted(calls)],"excerpts":[{"line":i,"text":lines[i-1].strip()[:200]} for i in hit[:35]],"status":"STATIC_CANDIDATE"}
    if inventory<90000:raise ValueError("incomplete C inventory")
    getters={fn for fn,r in candidates.items() if r["tags"]["reflection"] and r["tags"]["string_type13"]}
    # Follow both direct lookup callers and their callers, and find overlap
    # with candidate String reflection functions. Do not infer data flow from graph proximity.
    first=callers[LOOKUP];second={u for f in first for u in callers[f]}
    neighborhood=first|second
    graph=[]
    for fn in sorted(neighborhood|getters):
        for callee in sorted(calls_by.get(fn,set())):
            if fn in neighborhood or callee in CORE:
                graph.append({"caller":f"{fn:08x}","callee":f"{callee:08x}","lookup_neighborhood":fn in neighborhood,"string_candidate":callee in getters,"status":"DECOMPILE_CALL_CANDIDATE"})
    windows=[]
    # No assumption that a nearby decompile file is the real containing function.
    for target in UNKNOWN:
        off=locate(segs,target-BIAS,4)
        b=branch(struct.unpack_from("<I",data,off)[0],target-BIAS)
        if not b or b[0]+BIAS!=LOOKUP:raise ValueError("lookup BL mismatch")
        for delta in range(-0x60,0x64,4):
            va=target+delta;rva=va-BIAS;word=struct.unpack_from("<I",data,locate(segs,rva,4))[0]
            edge=branch(word,rva)
            windows.append({"lookup_call":f"{target:08x}","pc":f"{va:08x}","word":f"{word:08x}","branch_target":f"{edge[0]+BIAS:08x}" if edge else None,"kind":edge[1] if edge else None,"status":"RAW_WINDOW_BOUNDARY_UNCONFIRMED"})
    out.mkdir(parents=True,exist_ok=False)
    write(out/"reflection-string-candidates.jsonl",list(candidates.values()))
    write(out/"lookup-consumer-callgraph.jsonl",graph)
    write(out/"unattributed-lookup-call-windows.jsonl",windows)
    summary={"game":game,"elf_sha256":HASHES[game],"c_inventory":inventory,"string_type13_reflection_candidates":len(getters),"lookup_direct_c_callers":len(first),"lookup_second_hop":len(second),"graph_edges":len(graph),"direct_overlap":[r for r in graph if r["string_candidate"] and r["lookup_neighborhood"]],"raw_windows":len(windows),"iconname_getter_confirmed":False,"promoted":0}
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2),flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--upstream",type=Path,required=True);p.add_argument("--game",choices=("scarlet_main","violet_main"),required=True);p.add_argument("--prior",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.upstream.resolve(),a.game,a.prior,a.out)
if __name__=="__main__":main()
