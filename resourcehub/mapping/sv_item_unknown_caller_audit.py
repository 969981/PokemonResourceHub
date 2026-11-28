"""Recover bounded raw ARM64 field consumers without assuming Ghidra boundaries."""
import argparse,hashlib,json,struct,subprocess,sys
from pathlib import Path
from resourcehub.mapping.sv_item_selector_audit import REV,BIAS,write
FOCUS={0x018dbbf0,0x018dbbf8,0x019f8348,0x00cee868,0x0260d06c}
WINDOWS=((0x018dbbf0,0x018dc090),(0x019f82b0,0x019f84e0))
ANCHORS={0x018dbc80:0x03c2f372,0x019f838c:0x03c7edf8}
def run(upstream,game,out):
    if subprocess.check_output(["git","-C",str(upstream),"rev-parse","HEAD"],text=True).strip()!=REV:raise ValueError("upstream revision")
    sys.path.insert(0,str(upstream))
    from scripts.resource_pipeline.SVNativeImageSelectorAudit import HASHES,segments,adr_target,add_target
    from scripts.resource_pipeline.SVNativeImageSelectorFocus import branch,locate
    data=(upstream/"Unpack/4.0.0/exefs"/game/(game+".elf")).read_bytes()
    if hashlib.sha256(data).hexdigest()!=HASHES[game]:raise ValueError("ELF hash")
    segs=list(segments(data))
    def word(va):return struct.unpack_from("<I",data,locate(segs,va-BIAS,4))[0]
    def cstring(va):
        for s in segs:
            rva=va-BIAS
            if s["va"]<=rva<s["va"]+s["size"] and not s["flags"]&1:
                off=s["offset"]+rva-s["va"]
                end=data.find(b"\0",off,min(off+256,s["offset"]+s["size"]))
                if end<0:return None
                raw=data[off:end]
                return raw.decode("ascii") if raw and all(32<=b<=126 for b in raw) else None
        return None
    anchors=[]
    for pc,expected in ANCHORS.items():
        a=adr_target(word(pc),pc-BIAS)
        actual=add_target(word(pc+4),a[0],a[1]) if a and a[2] else None
        if actual is None or actual+BIAS!=expected:raise ValueError("field address mismatch")
        name=cstring(expected)
        if name is None:raise ValueError("missing field name")
        anchors.append({"pc":hex(pc),"field_address":hex(expected),"field":name,"status":"RAW_ELF_STRING_VERIFIED"})
    if anchors[1]["field"]!="ItemGroup":raise ValueError("ItemGroup mismatch")
    windows=[];strings=[]
    for start,end in WINDOWS:
        for va in range(start,end,4):
            w=word(va);edge=branch(w,va-BIAS)
            windows.append({"window_start":hex(start),"pc":hex(va),"word":f"{w:08x}","branch_target":hex(edge[0]+BIAS) if edge else None,"kind":edge[1] if edge else None,"status":"BOUNDED_RAW_CODE_NOT_FUNCTION_BOUNDARY"})
            a=adr_target(w,va-BIAS)
            if a is None:continue
            target=a[0] if not a[2] else add_target(word(va+4),a[0],a[1]) if va+4<end else None
            if target is None:continue
            name=cstring(target+BIAS)
            if name:strings.append({"pc":hex(va),"string_address":hex(target+BIAS),"text":name,"status":"ADJACENT_STRING_ADDRESS_CANDIDATE"})
    calls=[]
    for s in segs:
        if not s["flags"]&1:continue
        off,size,va=s["offset"],s["size"],s["va"]
        for i,(w,) in enumerate(struct.iter_unpack("<I",memoryview(data)[off:off+size-size%4])):
            pc=va+i*4;edge=branch(w,pc)
            if edge and edge[0]+BIAS in FOCUS:
                calls.append({"pc":hex(pc+BIAS),"target":hex(edge[0]+BIAS),"kind":edge[1],"word":f"{w:08x}","status":"RAW_BRANCH_TARGET_VERIFIED"})
    out.mkdir(parents=True,exist_ok=False)
    write(out/"unknown-caller-field-anchors.jsonl",anchors)
    write(out/"expanded-caller-windows.jsonl",windows)
    write(out/"expanded-caller-string-refs.jsonl",strings)
    write(out/"string-getter-and-wrapper-xrefs.jsonl",calls)
    summary={"game":game,"elf_sha256":HASHES[game],"field_anchors":anchors,"windows":len(windows),"string_refs":strings,"branches_by_target":{hex(t):sum(r["target"]==hex(t) for r in calls) for t in sorted(FOCUS)},"iconname_getter_confirmed":False,"promoted":0}
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2),flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--upstream",type=Path,required=True);p.add_argument("--game",choices=("scarlet_main","violet_main"),required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.upstream.resolve(),a.game,a.out)
if __name__=="__main__":main()
