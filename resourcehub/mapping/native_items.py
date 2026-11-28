"""Source-scoped native item-table to PNG mapping; static, not runtime proof."""
import argparse,csv,hashlib,json,re,shutil,sqlite3,struct
from collections import Counter,defaultdict
from contextlib import closing
from pathlib import Path,PurePosixPath
from resourcehub.database.unified import safe_path
from resourcehub.validation.pokemon_image_coverage import evidence,lines,load,digest

SPECS={
 "ZA":("2.0.2","341237c237735e62ccf1359642633d98addae6ac","Unpack/v2.0.2/romfs/arc/data.trpfs/virtual/world/exl/item_data/item_data/item_data.bin","128dc0c3e423486c3c753f8bf17f0186fa40d241"),
 "SV":("4.0.0","071b960b93558e4207271a645f619da98e0b5953","Unpack/4.0.0/romfs/arc/data.trpfs/virtual/world/data/item/itemdata/itemdata_array.bin","c5029fbeebad8c06d4034d07fb0a52df09cdaf65"),
 "SWSH":("1.3.2","becac49d005d40d0f97e6652a34cc313e739cf2b","v1.3.2/1/bin/pml/item/item.dat","6e2ec6e834bfabc44bbfb5b78643669c51e73187")
}

def git_blob(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()

class Flat:
    """Bounded reader for the explicitly declared Id/InternalName/IconName fields."""
    def __init__(self,b):self.b=b
    def bounds(self,p,n):
        if p<0 or n<0 or p+n>len(self.b):raise ValueError("FlatBuffer bounds")
    def read(self,p,fmt):
        self.bounds(p,struct.calcsize(fmt));return struct.unpack_from(fmt,self.b,p)[0]
    def u32(self,p):return self.read(p,"<I")
    def i32(self,p):return self.read(p,"<i")
    def u16(self,p):return self.read(p,"<H")
    def ref(self,p):
        d=self.u32(p)
        if d<4:raise ValueError("invalid offset")
        self.bounds(p+d,4);return p+d
    def field(self,t,k):
        vt=t-self.i32(t)
        n,sz=self.u16(vt),self.u16(vt+2)
        if n<4 or n%2 or sz<4:raise ValueError("invalid vtable")
        self.bounds(vt,n);self.bounds(t,sz)
        off=self.u16(vt+4+2*k) if 4+2*k<n else 0
        if not off:return None
        if off<4 or off+4>sz:raise ValueError("invalid field")
        return t+off
    def string(self,p):
        if p is None:return ""
        s=self.ref(p);n=self.u32(s);self.bounds(s+4,n+1)
        if self.b[s+4+n]!=0:raise ValueError("missing string terminator")
        return self.b[s+4:s+4+n].decode("utf-8")
    def tables(self):
        p=self.field(self.ref(0),0)
        if p is None:raise ValueError("missing Table")
        v=self.ref(p);n=self.u32(v)
        if not 0<n<=10000:raise ValueError("table count")
        self.bounds(v+4,n*4)
        return [self.ref(v+4+i*4) for i in range(n)]

def flat_items(b,game):
    f=Flat(b);seen=set();rows=[]
    for t in f.tables():
        p=f.field(t,0);i=f.i32(p) if p is not None else 0
        if i<0 or i in seen:raise ValueError("invalid or duplicate ItemData.Id")
        seen.add(i)
        icon=f.field(t,3 if game=="ZA" else 2)
        internal=f.field(t,2) if game=="ZA" else None
        if icon is None or (game=="ZA" and internal is None):raise ValueError("missing required ItemData string")
        rows.append(dict(item_id=i,icon_name=f.string(icon),internal_name=f.string(internal),record_offset=t,placeholder=i==0))
    return rows

def swsh_items(b):
    if len(b)<0x44:raise ValueError("Item8 header")
    u=lambda p:struct.unpack_from("<H",b,p)[0]
    n,physical,off=u(0),u(4),struct.unpack_from("<i",b,0x40)[0]
    if not (0<n<=10000 and 0<physical<=n and 0x44+2*n<=off and off+0x30*physical<=len(b)):raise ValueError("Item8 bounds")
    rows=[]
    for i in range(n):
        ix=u(0x44+2*i)
        if ix>=physical:raise ValueError("Item8 indirection")
        p=off+0x30*ix;sprite=u(p+0x1a)
        rows.append(dict(item_id=i,icon_name=f"item_{sprite:04d}",internal_name="",item_sprite=sprite,physical_record_index=ix,record_offset=p,placeholder=ix==0 or i==0))
    return rows

def assets(root,game):
    ver,rev,_,_=SPECS[game]
    p=root/game/ver/("items" if game=="SV" else "core")
    m=load(p/"manifest.json")
    if (m["game"],m["version"],m["source_revision"])!=(game,ver,rev):raise ValueError("package identity")
    inv=load(p/"_index/files.json");files={r["path"]:r for r in inv}
    if len(files)!=len(inv) or len(inv)!=m["files"]:raise ValueError("inventory count")
    by=defaultdict(list)
    def add(path,r,rel):
        f=files[rel]
        if game=="SV" and r["sha256"].lower()!=f["sha256"]:raise ValueError("SV evidence hash")
        by[path].append(dict(path=p.relative_to(root).as_posix()+"/"+rel,source_path=path,sha256=f["sha256"],width=f["width"],height=f["height"],texture=r))
    if game=="ZA":
        aliases=defaultdict(list)
        for r in lines(evidence(p,"2-source.jsonl")):
            if r["status"]=="PARSED" and r["path"].startswith("ui/tex/icon_item/"):aliases[r["blob"]].append(r["path"])
        for r in lines(evidence(p,"1-texture.jsonl")):
            if r.get("png_path") and r["category"]=="items":
                for path in aliases[r["blob"]]:add(path,r,"png/"+r["png_path"])
    elif game=="SV":
        for r in lines(evidence(p,"1-textures.jsonl")):
            if r["status"]=="PNG_STRUCTURE_VERIFIED":add(r["source_path"],r,r["output_path"])
    else:
        for r in lines(evidence(p,"1-assets.jsonl")):
            if r.get("local_png") and r.get("source_category")=="icon_item":add(r["source_path"],r,r["local_png"])
    return by,p

def join(game,items,by,static=None):
    names=defaultdict(list)
    if game=="SWSH":
        for p,rs in by.items():names[PurePosixPath(p).name].extend(rs)
    out=[]
    for item in items:
        token=item["icon_name"].removesuffix(".bntx");status="unresolved";matches=[];path=""
        if item["placeholder"]:status="placeholder"
        elif re.fullmatch(r"[A-Za-z0-9_]+",token):
            status="static_table_match"
            if game=="SWSH":matches=names.get(token+".bntx",[])
            else:
                prefix="ui/tex/icon_item/" if game=="ZA" else "appli/tex/icon_item/"
                path=prefix+token+"/"+token+".bntx";matches=by.get(path,[])
                if not matches and re.fullmatch(r"item_\d+",token):
                    t="item_"+str(int(token[5:])).zfill(4);candidate=prefix+t+"/"+t+".bntx"
                    if candidate!=path and by.get(candidate):
                        path=candidate;matches=by[path];status="candidate_zero_pad"
            if not matches:status="unresolved"
            elif len({m["path"] for m in matches})!=1:status="ambiguous"
            elif game=="SWSH" and not {m["texture"]["asset_id"] for m in matches} <= (static or {}).get(item["item_id"],set()):
                status="candidate_missing_crosscheck"
        if not matches:matches=[dict(path=None,source_path=path,sha256=None,width=None,height=None,texture=None)]
        out.extend(dict(game=game,**item,**m,status=status,runtime_verified=False) for m in matches)
    return out

def build(root,upstream,out,materialize=True):
    root,out=Path(root).resolve(),Path(out).resolve()
    if root==out or root in out.parents:raise ValueError("output inside assets")
    out.mkdir(parents=True,exist_ok=False)
    rows=[];summary={}
    for game,(ver,rev,table,oid) in SPECS.items():
        b=(upstream/game/table).read_bytes()
        if git_blob(b)!=oid:raise ValueError("native Git blob mismatch "+game)
        by,p=assets(root,game);items=swsh_items(b) if game=="SWSH" else flat_items(b,game)
        links=defaultdict(set)
        if game=="SWSH":
            expected={r["item_id"]:r["item_sprite"] for r in items}
            for r in lines(evidence(p,"2-semantic_links.jsonl")):
                if r["kind"]=="item_sprite" and r["status"]=="STATIC_TABLE_MATCH":
                    if expected[r["item_id"]]!=r["item_sprite"]:raise ValueError("Item8 crosscheck")
                    links[r["item_id"]].add(r["asset_id"])
        rs=join(game,items,by,links)
        if not any(r["status"] in ("static_table_match","candidate_zero_pad") for r in rs):raise ValueError("no joins "+game)
        for r in rs:
            r.update(version=ver,source_revision=rev,table_path=table,table_git_blob=oid,table_sha256=hashlib.sha256(b).hexdigest(),named_path=None)
            if r["status"]=="static_table_match":
                label=re.sub(r"[^a-zA-Z0-9_-]+","_",r["internal_name"]).strip("_").lower()[:70]
                name=f'item_{r["item_id"]:04d}'+("_"+label if label else "")+".png"
                r["named_path"]=game+"/"+ver+"/items/icon/"+name
                if materialize:
                    src=safe_path(root,r["path"])
                    if digest(src)!=r["sha256"]:raise ValueError("PNG hash mismatch")
                    dest=safe_path(out,"named/"+r["named_path"]);dest.parent.mkdir(parents=True,exist_ok=True)
                    if dest.exists() and digest(dest)!=r["sha256"]:raise ValueError("named collision")
                    if not dest.exists():shutil.copyfile(src,dest)
        summary[game]=dict(table_records=len(items),statuses=dict(Counter(r["status"] for r in rs)),
                           static_item_ids=len({r["item_id"] for r in rs if r["status"]=="static_table_match"}),
                           unique_images=len({r["path"] for r in rs if r["status"]=="static_table_match"}),
                           table_sha256=hashlib.sha256(b).hexdigest(),runtime_verified=False)
        rows.extend(rs)
    fields=sorted(set().union(*(r.keys() for r in rows)))
    def val(v):return json.dumps(v,ensure_ascii=False,sort_keys=True) if isinstance(v,(dict,list)) else v
    def values(r):return [val(r.get(k)) for k in fields]
    with (out/"native-items.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f);w.writerow(fields);w.writerows(map(values,rows))
    with (out/"native-items.jsonl").open("w",encoding="utf-8") as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+"\n")
    with closing(sqlite3.connect(out/"native-items.sqlite")) as db,db:
        db.execute("CREATE TABLE native_item_image ("+",".join(k+(" INTEGER" if k in ("item_id","item_sprite","record_offset","physical_record_index","width","height","placeholder","runtime_verified") else " TEXT") for k in fields)+")")
        db.executemany("INSERT INTO native_item_image VALUES ("+",".join("?" for _ in fields)+")",map(values,rows))
        db.execute("CREATE INDEX item_lookup ON native_item_image(game,item_id,status)")
        db.execute("CREATE INDEX reverse_image ON native_item_image(game,path)")
    report=dict(schema_version=1,sources=summary,materialized=materialize)
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("assets","upstream","out"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--index-only",action="store_true")
    a=p.parse_args();print(json.dumps(build(a.assets,a.upstream,a.out,not a.index_only),indent=2))
if __name__=="__main__":main()
