"""Read-only SV ItemData receiver/selector research. Findings remain candidates."""
import argparse,bisect,hashlib,json,re,struct,subprocess,sys
from collections import Counter,defaultdict
from pathlib import Path

REV="071b960b93558e4207271a645f619da98e0b5953"
BIAS=0x100000
OFFSETS=(0x1b18,0x1b20,0x1b28,0x1b30,0x1b38,0x1b48,0x1b50,0x1b60,0x1b70,0x1b78,0x1b88,0x1b90,0x1ba0)
CORE={0x02112f54,0x00a2bd98,0x00dc5c18,0x019215e0,0x00fb9e50,0x00fb4dd0,0x01831094,0x01831190,0x018dc090,0x01830ec4,0x018312bc,0x01830f6c,0x02113b0c,0x021133fc,0x02113570,0x021136e4,0x01a566bc,0x00efa07c,0x00e90ee0}
OWNER_RX=re.compile(r"\b(?:PTR_)?DAT_047d89(?:00|08|10)\b",re.I)
CALL=re.compile(r"\bFUN_([0-9a-f]{8})\s*\(",re.I)
PATH_RX=re.compile(r"item_dummy|itemdata_array|IconName|ItemIcon|appli[/\\]tex[/\\]icon_item|item_%[0-9]*[du]|icon_item|item_[0-9]{3,4}(?![0-9])",re.I)
OFF_RX={o:re.compile(rf"(?:\+\s*(?:0x{o:x}|{o})\b|\[\s*(?:0x{o//8:x}|{o//8})\s*\])",re.I) for o in OFFSETS}

def analyze_c(src,fn):
    lines=src.splitlines()
    offsets={str(hex(o)):[i for i,l in enumerate(lines,1) if rx.search(l)] for o,rx in OFF_RX.items()}
    offsets={k:v for k,v in offsets.items() if v}
    markers=[i for i,l in enumerate(lines,1) if PATH_RX.search(l)]
    owner_lines=[i for i,l in enumerate(lines,1) if OWNER_RX.search(l)]
    calls={int(m.group(1),16) for m in CALL.finditer(src)}-{fn}
    if not offsets and not markers and not owner_lines and fn not in CORE and not calls.intersection(CORE):return None,calls
    evidence=sorted(set(markers)|set(owner_lines)|{i for v in offsets.values() for i in v})
    row={"function":f"{fn:08x}","offset_lines":offsets,"path_lines":markers,"owner_global_lines":owner_lines,
         "calls_core":[f"{x:08x}" for x in sorted(calls&CORE)],
         "excerpts":[{"line":i,"text":lines[i-1].strip()[:200]} for i in evidence[:16]],
         "status":"DECOMPILE_CANDIDATE"}
    return row,calls

def arm_field(word):
    # Unsigned immediate LDR/STR X and W, or ADD X immediate; base identity unproven.
    op=word&0xffc00000
    if op in (0xf9400000,0xf9000000,0xb9400000,0xb9000000):
        return ((word>>10)&0xfff)*(8 if op in (0xf9400000,0xf9000000) else 4)
    if word&0xff800000==0x91000000:
        return ((word>>10)&0xfff)<<(12 if word&(1<<22) else 0)
    return None

def write(path,rows):
    with path.open("w",encoding="utf-8") as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+"\n")

def run(upstream,game,out):
    if subprocess.check_output(["git","-C",str(upstream),"rev-parse","HEAD"],text=True).strip()!=REV:raise ValueError("upstream revision")
    sys.path.insert(0,str(upstream))
    from scripts.resource_pipeline.SVNativeImageSelectorAudit import HASHES,segments,xrefs,TEXT
    from scripts.resource_pipeline.SVNativeImageSelectorFocus import branch,locate
    base=upstream/"Unpack/4.0.0/exefs"/game
    data=(base/(game+".elf")).read_bytes()
    if hashlib.sha256(data).hexdigest()!=HASHES[game]:raise ValueError("ELF hash")
    segs=list(segments(data));croot=base/"ghidra12.2/c"
    entries=sorted(int(p.stem,16) for p in croot.glob("*.c") if re.fullmatch(r"[0-9a-fA-F]{8}",p.stem))
    if len(entries)<90000:raise ValueError("incomplete C inventory")
    def owner(pc):
        i=bisect.bisect_right(entries,pc)-1
        return entries[i] if i>=0 else None
    rows=[];callers=defaultdict(set);candidates=set()
    for fn in entries:
        p=croot/f"{fn:08x}.c";raw=p.read_bytes()
        row,calls=analyze_c(raw.decode("utf-8",errors="replace"),fn)
        for callee in calls:callers[callee].add(fn)
        if row:
            row["c_sha256"]=hashlib.sha256(raw).hexdigest()
            rows.append(row);candidates.add(fn)
    focus=CORE|{int(r["function"],16) for r in rows if r["owner_global_lines"] or (r["offset_lines"] and (r["path_lines"] or len(r["offset_lines"])>=2))}
    edges=[];fields=[]
    for s in segs:
        if not s["flags"]&1:continue
        off,size,va=s["offset"],s["size"],s["va"]
        for i,(word,) in enumerate(struct.iter_unpack("<I",memoryview(data)[off:off+size-size%4])):
            pc=va+i*4
            b=branch(word,pc)
            if b and b[0]+BIAS in focus:
                fn=owner(pc+BIAS)
                edges.append({"pc":f"{pc+BIAS:08x}","callee":f"{b[0]+BIAS:08x}","caller_nearest":f"{fn:08x}" if fn is not None else None,"kind":b[1],"word":f"{word:08x}","c_call_corroborated":fn in callers[b[0]+BIAS]})
            field=arm_field(word)
            if field in OFFSETS:
                fn=owner(pc+BIAS)
                if fn in candidates:
                    fields.append({"pc":f"{pc+BIAS:08x}","owner_nearest":f"{fn:08x}","offset":hex(field),"word":f"{word:08x}","status":"RAW_IMMEDIATE_NOT_RECEIVER_PROOF"})
    strings=[]
    for s in segs:
        if s["flags"]&1:continue
        for m in TEXT.finditer(data,s["offset"],s["offset"]+s["size"]):
            text=m.group()[:-1].decode("ascii")
            if PATH_RX.search(text):
                strings.append({"va":s["va"]+m.start()-s["offset"],"file_offset":m.start(),"text":text})
    # Exact suffix references matter: compiler string pooling may merge Id/IconName
    # into a longer string. Preserve start address of each exact token.
    tokens=(b"Id",b"IconName",b"values",b"ItemGroup",b"item_dummy",b"item_%04d",b"item_%03d")
    exact=[]
    for s in segs:
        if s["flags"]&1:continue
        for token in tokens:
            start=s["offset"]
            while True:
                pos=data.find(token+b"\0",start,s["offset"]+s["size"])
                if pos<0:break
                exact.append({"va":s["va"]+pos-s["offset"],"file_offset":pos,"text":token.decode(),"suffix_pooled":pos>s["offset"] and 32<=data[pos-1]<=126})
                start=pos+1
    all_strings={r["va"]:r for r in strings+exact}
    refs=xrefs(data,segs,list(all_strings.values()))
    for r in refs:
        r["pc_ghidra"]=f"{r['pc']+BIAS:08x}"
        fn=owner(r["pc"]+BIAS);r["owner_nearest"]=f"{fn:08x}" if fn is not None else None
    anchors=[]
    for addr in (0x3bd55c1,0x3ca751d,0x3c78377,0x03c19e97):
        off=locate(segs,addr-BIAS,1);end=data.find(b"\0",off,off+256)
        if end<0:raise ValueError("unbounded anchor string")
        anchors.append({"ghidra_va":hex(addr),"text":data[off:end].decode("ascii",errors="replace"),"file_offset":off})
    tree=[]
    p=subprocess.Popen(["git","-C",str(upstream),"ls-tree","-r","--name-only","HEAD"],stdout=subprocess.PIPE,text=True,encoding="utf-8",errors="replace")
    for line in p.stdout:
        line=line.rstrip("\n")
        if re.search(r"item_dummy|dummy_icon_item|icon_item.*dummy",line,re.I):tree.append({"path":line,"status":"PATH_NAME_CANDIDATE"})
    if p.wait()!=0:raise ValueError("git tree scan failed")
    out.mkdir(parents=True,exist_ok=False)
    for name,seq in (("receiver-candidates",rows),("direct-branches",edges),("raw-field-immediates",fields),("item-strings",strings),("item-string-xrefs",refs),("loader-string-anchors",anchors),("dummy-path-candidates",tree)):
        write(out/(name+".jsonl"),seq)
    parsed_fields={hex(o) for o in (0x1b18,0x1b20,0x1b28)}
    write(out/"parsed-itemdata-consumers.jsonl",[r for r in rows if parsed_fields.intersection(r["offset_lines"])])
    write(out/"itemdata-owner-global-candidates.jsonl",[r for r in rows if r["owner_global_lines"]])
    write(out/"exact-field-string-candidates.jsonl",exact)
    lookup=0x018dc090
    lookup_edges=[r for r in edges if r["callee"]==f"{lookup:08x}"]
    # Nearest entry is not a certified caller boundary; record corroboration.
    write(out/"item-id-lookup-callers.jsonl",lookup_edges)
    upstream_callers=sorted(callers[lookup])
    uses=[]
    for fn in upstream_callers:
        raw=(croot/f"{fn:08x}.c").read_bytes()
        src=raw.decode("utf-8",errors="replace")
        ls=src.splitlines()
        hits=[i for i,l in enumerate(ls,1) if re.search(r'FUN_018dc090|IconName|ItemGroup|WorkPp|bsearch|local_.*=\s*"(?:Id|Price|BP)"',l,re.I)]
        uses.append({"function":f"{fn:08x}","c_sha256":hashlib.sha256(raw).hexdigest(),"lines":[{"line":i,"text":ls[i-1].strip()[:200]} for i in hits[:60]],"status":"LOOKUP_CONSUMER_CANDIDATE"})
    write(out/"item-id-lookup-consumers.jsonl",uses)
    exact_addresses={r["va"]:r["text"] for r in exact}
    write(out/"exact-field-string-xrefs.jsonl",[dict(r,field=exact_addresses[r["target"]]) for r in refs if r["target"] in exact_addresses])
    report={"game":game,"elf_sha256":HASHES[game],"c_functions":len(entries),"receiver_candidates":len(rows),"focus_functions":len(focus),"direct_branches":len(edges),"raw_field_immediates":len(fields),"item_strings":len(strings),"string_xrefs":len(refs),"dummy_path_candidates":len(tree),"loader_strings":anchors,"id_lookup_branch_count":len(lookup_edges),"id_lookup_c_consumers":len(uses),"exact_field_strings":len(exact),"selector_confirmed":False,"promoted":0}
    (out/"summary.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--upstream",type=Path,required=True);p.add_argument("--game",choices=("scarlet_main","violet_main"),required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.upstream.resolve(),a.game,a.out)
if __name__=="__main__":main()
