"""Audit native SV icon namespace and dummy texture equivalence, without runtime claims."""
import argparse,hashlib,json,re,struct,subprocess
from collections import Counter
from pathlib import Path
from resourcehub.mapping.native_items import SPECS,git_blob,flat_items
from resourcehub.mapping.sv_item_selector_audit import write

ROOT="Unpack/4.0.0/romfs/arc/data.trpfs/virtual/appli/tex/icon_item"
TREE="33405d3964d39f49cf919f631073473451e82598"
EXPECTED_DUMMY=set(range(1837,1842))|set(range(1947,1956))

def sha(raw):return hashlib.sha256(raw).hexdigest()
def inspect_texture(raw):
    # This fixed SV icon layout is validated, not a general BNTX decoder.
    if raw[:4]!=b"BNTX" or raw[496:500]!=b"BRTI":raise ValueError("unexpected BNTX layout")
    w,h=struct.unpack_from("<II",raw,496+36)
    data_size=struct.unpack_from("<I",raw,496+80)[0]
    if (len(raw),w,h,data_size) not in ((8296,64,64,4096),(45160,160,160,40960)):
        raise ValueError("unexpected icon dimensions/size")
    # Explicitly named raw comparison region for this fixed layout.
    return {"width":w,"height":h,"data_size":data_size,"raw_region_offset":4096,
            "raw_region_sha256":sha(raw[4096:4096+data_size])}

def run(upstream,out):
    ver,rev,table,oid=SPECS["SV"]
    def git(*args):return subprocess.check_output(["git","-C",str(upstream),*args],text=True).strip()
    if git("rev-parse","HEAD")!=rev:raise ValueError("source revision")
    if git("rev-parse",f"HEAD:{ROOT}")!=TREE:raise ValueError("icon tree mismatch")
    raw=(upstream/table).read_bytes()
    if git_blob(raw)!=oid:raise ValueError("ItemData blob mismatch")
    items=flat_items(raw,"SV")
    files={}
    for l in git("ls-tree","-r","-l","HEAD",ROOT).splitlines():
        meta,path=l.split("\t",1);mode,typ,blob,size=meta.split()
        m=re.fullmatch(re.escape(ROOT)+r"/item_(\d{4})/item_\1\.bntx",path)
        if typ!="blob" or not m:raise ValueError("unexpected icon namespace entry")
        n=int(m[1]);files[n]={"resource_number":n,"path":path,"git_blob":blob,"byte_size":int(size)}
    if set(files)!=set(range(2558)):raise ValueError("non-contiguous icon namespace")
    dims=Counter();regions=Counter();data={}
    for n,row in sorted(files.items()):
        b=(upstream/row["path"]).read_bytes()
        if len(b)!=row["byte_size"] or git_blob(b)!=row["git_blob"]:raise ValueError("texture blob mismatch")
        info=inspect_texture(b);row.update(info)
        dims[f'{info["width"]}x{info["height"]}']+=1
        regions[info["raw_region_sha256"]]+=1
        if n in EXPECTED_DUMMY|{0}:data[n]=b
    dummy_ids={r["item_id"] for r in items if r["icon_name"]=="item_dummy"}
    if dummy_ids!=EXPECTED_DUMMY:raise ValueError("dummy ID set drift")
    dummy=[];joins=[]
    for r in items:
        token=r["icon_name"];i=r["item_id"]
        if i in dummy_ids:
            b=data[i];base=data[0]
            diff=[k for k,(x,y) in enumerate(zip(b,base)) if x!=y]
            equal=len(b)==len(base) and b[4096:8192]==base[4096:8192]
            if not equal or any(k>=4096 for k in diff):raise ValueError("dummy region mismatch")
            dummy.append({"item_id":i,"icon_name":token,"id_numbered_file":files[i],"reference_file":files[0],
                          "different_byte_offsets":diff,"raw_region_equal":equal,
                          "status":"STATIC_EQUIVALENT_PLACEHOLDER_CANDIDATE","runtime_verified":False})
            continue
        m=re.fullmatch(r"item_(\d+)",token)
        if m and int(m[1]) in files:
            n=int(m[1]);status="exact_name" if token==f"item_{n:04d}" else "candidate_zero_pad"
            joins.append({"item_id":i,"icon_name":token,"candidate":files[n],"status":status,"runtime_verified":False})
        else:joins.append({"item_id":i,"icon_name":token,"status":"unresolved","runtime_verified":False})
    out.mkdir(parents=True,exist_ok=False)
    write(out/"native-icon-inventory.jsonl",list(files.values()))
    write(out/"native-icon-name-joins.jsonl",joins)
    write(out/"dummy-equivalent-textures.jsonl",dummy)
    summary={"game":"SV","version":ver,"source_revision":rev,"tree":TREE,"table_sha256":sha(raw),
             "files":len(files),"dimensions":dict(dims),"raw_region_groups":len(regions),
             "item_rows":len(items),"joins":dict(Counter(r["status"] for r in joins)),
             "dummy_equivalent":len(dummy),"runtime_verified":False,"promoted":0}
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--upstream",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.upstream,a.out)
if __name__=="__main__":main()
