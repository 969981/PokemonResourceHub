"""Read-only hash-key audit for SV ItemData and native icon paths; no semantic promotion."""
import argparse,bisect,hashlib,json,re,struct,subprocess,sys
from collections import Counter,defaultdict
from pathlib import Path
from resourcehub.mapping.native_items import SPECS,flat_items,git_blob
from resourcehub.mapping.sv_item_selector_audit import REV,BIAS,CALL,write

SEED=0xcbf29ce484222645
PRIME=0x100000001b3
MASK=(1<<64)-1
CONTROLS={"values":0xfbec41851566601b,"Tag":0x27366b26c0d28d33}
FOCUS=("IconName","item_dummy","item_%04d","item_%03d","icon_item","appli/tex/icon_item",
       "item_332","item_0332","item_0000","appli/tex/icon_item/item_0332/item_0332.bntx",
       "appli/tex/icon_item/item_0000/item_0000.bntx")
ROOT="Unpack/4.0.0/romfs/arc/data.trpfs/virtual/appli/tex/icon_item"
TREE="33405d3964d39f49cf919f631073473451e82598"
HEX=re.compile(r"(?<![0-9a-fA-F])(?:0x|DAT_|UNK_)([0-9a-fA-F]{16})(?![0-9a-fA-F])")
GETTERS={0x00cee868,0x0260d06c,0x018dc090,0x01159bb0,0x01156fb0}
def native_hash(s):
    h=SEED
    for b in s.encode("ascii"):h=((h^b)*PRIME)&MASK
    return h

def move_wide(w):
    # Only 64-bit MOVZ/MOVN/MOVK. W aliases, logical immediates and other
    # constant synthesis patterns are outside this deliberately limited scan.
    op=w&0xff800000
    if op not in (0xd2800000,0x92800000,0xf2800000):return None
    return op,w&31,(w>>21&3)*16,(w>>5)&0xffff

def contiguous_wide(words,start):
    a=move_wide(words[start])
    if not a or a[0]==0xf2800000 or a[1]==31:return
    op,reg,shift,imm=a
    v=(imm<<shift) if op==0xd2800000 else (~(imm<<shift)&MASK)
    yield start,v,reg
    # An adjacent write to the same X register is exact straight-line
    # instruction semantics, not proof of reachability or subsequent use.
    for k in range(start+1,min(start+4,len(words))):
        b=move_wide(words[k])
        if not b or b[0]!=0xf2800000 or b[1]!=reg:break
        _,_,shift,imm=b
        v=(v&~(0xffff<<shift))|(imm<<shift)
        yield k,v,reg

def run(upstream,game,out):
    def git(*args):return subprocess.check_output(["git","-C",str(upstream),*args],text=True).strip()
    if git("rev-parse","HEAD")!=REV or git("rev-parse",f"HEAD:{ROOT}")!=TREE:raise ValueError("source identity")
    sys.path.insert(0,str(upstream))
    from scripts.resource_pipeline.SVNativeImageSelectorAudit import HASHES,segments,adr_target,add_target
    from scripts.resource_pipeline.SVNativeImageSelectorFocus import branch
    _,_,table,blob=SPECS["SV"]
    raw=(upstream/table).read_bytes()
    if git_blob(raw)!=blob:raise ValueError("ItemData blob")
    items=flat_items(raw,"SV")
    if len(items)!=1148:raise ValueError("unexpected ItemData count")
    tokens=defaultdict(set)
    def add(s,kind):
        if s:tokens[s].add(kind)
    for s,h in CONTROLS.items():
        if native_hash(s)!=h:raise ValueError("known hash control")
        add(s,"known_control")
    for s in FOCUS:add(s,"focus")
    for r in items:add(r["icon_name"],"itemdata_icon_name")
    for i in range(2558):
        s=f"item_{i:04d}"
        add(s,"native_resource_token")
        add(f"appli/tex/icon_item/{s}/{s}.bntx","native_full_path")
        add(f"appli/tex/icon_item/{s}/{s}","candidate_extensionless_path")
    byhash=defaultdict(list)
    for s,kinds in sorted(tokens.items()):byhash[native_hash(s)].append({"token":s,"kinds":sorted(kinds)})
    focus_hashes={native_hash(s) for s in FOCUS+tuple(CONTROLS)}
    base=upstream/"Unpack/4.0.0/exefs"/game
    data=(base/(game+".elf")).read_bytes()
    if hashlib.sha256(data).hexdigest()!=HASHES[game]:raise ValueError("ELF SHA256")
    segs=list(segments(data));croot=base/"ghidra12.2/c"
    entries=sorted(int(p.stem,16) for p in croot.glob("*.c") if re.fullmatch(r"[0-9a-fA-F]{8}",p.stem))
    if len(entries)<90000:raise ValueError("incomplete C inventory")
    def owner(pc):
        i=bisect.bisect_right(entries,pc)-1
        return f"{entries[i]:08x}" if i>=0 else None
    def match(h):
        return {"hash64":f"{h:016x}","tokens":byhash[h],"focus":h in focus_hashes}
    c_hits=[]
    for fn in entries:
        raw_c=(croot/f"{fn:08x}.c").read_bytes()
        src=raw_c.decode("utf-8",errors="replace")
        hits=[m for m in HEX.finditer(src) if int(m[1],16) in byhash]
        if not hits:continue
        calls={int(m[1],16) for m in CALL.finditer(src)}-{fn}
        for m in hits:
            line=src.count("\n",0,m.start())+1
            text=src.splitlines()[line-1].strip()
            c_hits.append(dict(match(int(m[1],16)),function=f"{fn:08x}",line=line,
                c_sha256=hashlib.sha256(raw_c).hexdigest(),excerpt=text[:240],
                same_function_focus_calls=[f"{x:08x}" for x in sorted(calls&GETTERS)],
                status="DECOMPILE_HASH_CONSTANT_CANDIDATE"))
    literal=[];literal_byva={}
    for s in segs:
        if s["flags"]&1:continue
        start=s["offset"];end=start+s["size"]
        # Check every aligned u64 and any unaligned focus token. Other unaligned
        # values are not covered; record search scope in summary.
        aligned=start+(-s["va"])%8
        positions={}
        for i,(h,) in enumerate(struct.iter_unpack("<Q",memoryview(data)[aligned:end-(end-aligned)%8])):
            if h in byhash:positions[aligned+i*8]=h
        for h in focus_hashes:
            p=start
            needle=struct.pack("<Q",h)
            while True:
                p=data.find(needle,p,end)
                if p<0:break
                positions[p]=h;p+=1
        for pos,h in sorted(positions.items()):
            va=s["va"]+pos-start
            literal.append(dict(match(h),va=hex(va+BIAS),file_offset=pos,
                aligned8=va%8==0,status="NONEXEC_LITERAL_CANDIDATE"))
            literal_byva[va]=h
    moves=[];refs=[]
    pages={a&~0xfff for a in literal_byva}
    for s in segs:
        if not s["flags"]&1:continue
        off,size,va=s["offset"],s["size"],s["va"]
        # Cast is safe only on a little-endian host (the CI runner is x64).
        if sys.byteorder!="little":raise ValueError("little-endian host required")
        words=memoryview(data)[off:off+size-size%4].cast("I")
        for i,w in enumerate(words):
            pc=va+i*4
            if w&0xff800000 in (0xd2800000,0x92800000):
                for j,h,reg in contiguous_wide(words,i):
                    if h not in byhash:continue
                    endpc=va+j*4
                    calls=[]
                    for k in range(j+1,min(j+17,len(words))):
                        b=branch(words[k],va+k*4)
                        if b:calls.append({"pc":hex(va+k*4+BIAS),"target":hex(b[0]+BIAS),"kind":b[1]})
                    moves.append(dict(match(h),start_pc=hex(pc+BIAS),end_pc=hex(endpc+BIAS),register=reg,
                        words=[f"{x:08x}" for x in words[i:j+1]],owner_nearest=owner(pc+BIAS),
                        following_branches=calls,status="CONTIGUOUS_CONSTANT_NOT_ARGUMENT_PROOF"))
            if not literal_byva:continue
            if w&0xff000000==0x58000000:
                imm=(w>>5)&0x7ffff
                if imm&0x40000:imm-=0x80000
                target=pc+imm*4
                if target in literal_byva:
                    refs.append(dict(match(literal_byva[target]),pc=hex(pc+BIAS),target=hex(target+BIAS),kind="LDR_X_LITERAL",word=f"{w:08x}",owner_nearest=owner(pc+BIAS)))
            if w&0x1f000000==0x10000000:
                a=adr_target(w,pc)
                if not a:continue
                target,reg,page=a
                kind="ADR"
                if page:
                    if target not in pages or i+1>=len(words):continue
                    nxt=words[i+1]
                    final=add_target(nxt,target,reg)
                    kind="ADRP_ADD_ADJACENT"
                    if final is None and nxt&0xffc00000==0xf9400000 and (nxt>>5)&31==reg:
                        final=target+((nxt>>10)&0xfff)*8
                        kind="ADRP_LDR_X_ADJACENT"
                    target=final
                if target in literal_byva:
                    refs.append(dict(match(literal_byva[target]),pc=hex(pc+BIAS),target=hex(target+BIAS),kind=kind,word=f"{w:08x}",owner_nearest=owner(pc+BIAS)))
    out.mkdir(parents=True,exist_ok=False)
    write(out/"hash-dictionary.jsonl",[dict(match(h)) for h in sorted(byhash)])
    write(out/"decompiled-hash-candidates.jsonl",c_hits)
    write(out/"literal-hash-candidates.jsonl",literal)
    write(out/"mov-wide-hash-candidates.jsonl",moves)
    write(out/"literal-hash-xrefs.jsonl",refs)
    controls={s:{k:sum(r["hash64"]==f"{h:016x}" for r in rows) for k,rows in
        (("c",c_hits),("literal",literal),("mov",moves),("xref",refs))} for s,h in CONTROLS.items()}
    if not all(x["c"]>0 for x in controls.values()):raise ValueError("known decompile hash controls missing")
    summary={"game":game,"elf_sha256":HASHES[game],"source_revision":REV,"seed":hex(SEED),"prime":hex(PRIME),
        "itemdata_records":len(items),"native_icon_tree":TREE,"tokens":len(tokens),"distinct_hashes":len(byhash),
        "hash_collisions":sum(len(x)>1 for x in byhash.values()),"controls":controls,
        "c_inventory":len(entries),"c_hits":len(c_hits),"literal_hits":len(literal),"mov_hits":len(moves),"literal_xrefs":len(refs),
        "focus_hits":{k:sum(r["focus"] for r in rows) for k,rows in (("c",c_hits),("literal",literal),("mov",moves),("xref",refs))},
        "search_scope":"ASCII original seed; C 16-digit hex constants; aligned u64 data + unaligned focus; contiguous MOVZ/MOVN + MOVK; adjacent ADRP+ADD/LDR and LDR literal only",
        "selector_confirmed":False,"runtime_verified":False,"promoted":0}
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2),flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--upstream",type=Path,required=True);p.add_argument("--game",choices=("scarlet_main","violet_main"),required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.upstream.resolve(),a.game,a.out)
if __name__=="__main__":main()
