"""Add native item tables to a pinned nine-source V2 catalog, without changing assets."""
import argparse,hashlib,json,shutil,sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile
from resourcehub.mapping.native_items import SPECS,assets
from resourcehub.database.unified import safe_path
BASE_SHA="595c319ae278cbccb9fe21a7226a1b4efe18d7353e0a07db48c98ee1d2a4c424"
PINS={"native-items.jsonl":"e1e7c10fcb75307368d1a0513df8927a61d2d66e0f27c6f7fbd2e2eb87bd8d8b",
"native-item-names.jsonl":"3db621fdee6de5668c2474066dce1bdee9bf73e0b355dcb29e82c0508ee6324a",
"sv-item-business-fields.jsonl":"62692c10943de0aa547f49d2010a3293ac461012b548f0be6c276f8f175cd05e",
"native-icon-name-joins.jsonl":"eb46b2d79e98738990f501f5b122bca5e576d1e8ea9c37e47e16ff3c0c82365e",
"dummy-equivalent-textures.jsonl":"eaa98eeef92f5d7f8ff87eb920ca77245974c7cd2bbc397083b7ef4376752eff"}
COUNTS={"ZA":535,"SV":1148,"SWSH":1608}
DUMMY=set(range(1837,1842))|set(range(1947,1956))
SOURCES={"HOME","PKHEX","ZA","SV","SWSH","LA","BDSP","LGPE","POKOPIA"}
STATUS={"static_table_match":"verified_crosswalk","candidate_zero_pad":"candidate","static_equivalent_placeholder":"placeholder"}
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def j(r):return json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def rows(folder,name):
    p=folder/name
    if sha(p)!=PINS[name]:raise ValueError("input digest "+name)
    with p.open(encoding="utf-8") as f:return [json.loads(l) for l in f if l.strip()]
def schema(db):
    db.executescript("""
    CREATE TABLE native_item(source_id TEXT NOT NULL REFERENCES catalog_source(id),
      item_id INTEGER NOT NULL, icon_name TEXT NOT NULL,internal_name TEXT NOT NULL,
      mapping_grade TEXT NOT NULL,placeholder INTEGER NOT NULL CHECK(placeholder IN(0,1)),
      runtime_verified INTEGER NOT NULL CHECK(runtime_verified=0),
      table_sha256 TEXT NOT NULL,record_offset INTEGER NOT NULL,metadata_json TEXT NOT NULL,
      PRIMARY KEY(source_id,item_id));
    CREATE TABLE native_item_name(source_id TEXT NOT NULL,item_id INTEGER NOT NULL,language TEXT NOT NULL,
      display_name TEXT NOT NULL,evidence_json TEXT NOT NULL,PRIMARY KEY(source_id,item_id,language),
      FOREIGN KEY(source_id,item_id) REFERENCES native_item(source_id,item_id));
    CREATE INDEX native_item_name_search ON native_item_name(source_id,language,display_name);
    CREATE TABLE native_item_image_evidence(source_id TEXT NOT NULL,item_id INTEGER NOT NULL,
      grade TEXT NOT NULL,file_id INTEGER,original_resource_path TEXT NOT NULL,evidence_json TEXT NOT NULL,
      PRIMARY KEY(source_id,item_id,grade),FOREIGN KEY(source_id,item_id) REFERENCES native_item(source_id,item_id),
      FOREIGN KEY(source_id,file_id) REFERENCES asset_file(source_id,id));
    """)
def build(base,native,namespace,root,out):
    base,native,namespace,root,out=map(lambda p:Path(p).resolve(),(base,native,namespace,root,out))
    if out.exists() or base==out:raise FileExistsError(out)
    if sha(base)!=BASE_SHA:raise ValueError("nine-source base digest")
    rr=rows(native,"native-items.jsonl"); names=rows(native,"native-item-names.jsonl")
    business={r["item_id"]:r for r in rows(native,"sv-item-business-fields.jsonl")}
    joins={r["item_id"]:r for r in rows(namespace,"native-icon-name-joins.jsonl")}
    dummy={r["item_id"]:r for r in rows(namespace,"dummy-equivalent-textures.jsonl")}
    if set(dummy)!=DUMMY or len(joins)!=1134 or set(business)!=set(joins)|DUMMY:raise ValueError("SV namespace inventory")
    if Counter(r["game"] for r in rr)!=COUNTS or len({(r["game"],r["item_id"]) for r in rr})!=3291:raise ValueError("native item count")
    sv,_=assets(root,"SV")
    def find_png(path):
        found={r["path"]:r for r in sv.get(path,[])}
        if len(found)!=1:raise ValueError("missing or ambiguous native texture "+path)
        r=next(iter(found.values()))
        if sha(safe_path(root,r["path"]))!=r["sha256"]:raise ValueError("PNG digest")
        return r
    ref=find_png("appli/tex/icon_item/item_0000/item_0000.bntx")
    out.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=out.parent,suffix=".sqlite",delete=False) as f:tmp=Path(f.name)
    try:
        shutil.copyfile(base,tmp)
        with closing(sqlite3.connect(tmp)) as db,db:
            db.execute("PRAGMA foreign_keys=ON")
            if db.execute("PRAGMA user_version").fetchone()[0]!=2:raise ValueError("base schema")
            src={x[0]:x[1:] for x in db.execute("SELECT id,version,revision FROM catalog_source")}
            if set(src)!=SOURCES:raise ValueError("base source set")
            before=dict(db.execute("SELECT source_id,count(*) FROM asset_file GROUP BY source_id"))
            before_l=db.execute("SELECT count(*) FROM resource_lookup").fetchone()[0]
            if sum(before.values())!=81628:raise ValueError("base inventory")
            schema(db)
            reused=inserted=0
            for r in rr:
                g,i=r["game"],r["item_id"];v,rev,_,oid=SPECS[g]
                if src[g]!=(v,rev) or (r["version"],r["source_revision"],r["table_git_blob"])!=(v,rev,oid) or r["runtime_verified"]:
                    raise ValueError("native identity")
                grade=r["status"];path=r["path"];digest=r["sha256"];native_path=r["source_path"]
                ev=dict(r);meta=dict(r)
                if g=="SV":
                    b=business[i]
                    if (b["icon_name"],b["record_offset"])!=(r["icon_name"],r["record_offset"]):raise ValueError("business mismatch")
                    meta["business_fields"]=b
                    if i in dummy:
                        d=dummy[i];original=d["id_numbered_file"]["path"].split("/virtual/",1)[1]
                        png=find_png(original)
                        if not d["raw_region_equal"] or d["runtime_verified"] or png["sha256"]!=ref["sha256"]:raise ValueError("placeholder PNG equivalence")
                        grade="static_equivalent_placeholder";path=png["path"];digest=png["sha256"];native_path=original
                        ev["dummy_equivalence"]=d;ev["png"]=png
                    else:
                        q=joins[i];original=q["candidate"]["path"].split("/virtual/",1)[1]
                        expected="exact_name" if grade=="static_table_match" else "candidate_zero_pad"
                        if q["icon_name"]!=r["icon_name"] or q["status"]!=expected or original!=native_path:raise ValueError("namespace mismatch")
                        ev["namespace_join"]=q
                db.execute("INSERT INTO native_item VALUES (?,?,?,?,?,?,?,?,?,?)",(g,i,r["icon_name"],r["internal_name"],grade,int(r["placeholder"] or i in dummy and g=="SV"),0,r["table_sha256"],r["record_offset"],j(meta)))
                fid=None
                if path:
                    f=db.execute("SELECT id,sha256,status FROM asset_file WHERE source_id=? AND relative_path=?",(g,path)).fetchone()
                    if not f or f[1]!=digest or f[2]=="quarantined_dimension":raise ValueError("catalog asset mismatch "+path)
                    if grade not in STATUS:raise ValueError("unexpected mapped grade")
                    fid=f[0]
                    existing=db.execute("SELECT id,file_id,status,evidence,metadata FROM resource_lookup WHERE source_id=? AND namespace=? AND kind='item' AND business_key=? AND variant=''",(g,g+".NativeItemID",str(i))).fetchall()
                    evidence=grade+"; native table and pinned image evidence; runtime unverified"
                    lookup_meta={"grade":grade,"runtime_verified":False}
                    if existing:
                        if g!="SWSH" or grade!="static_table_match" or len(existing)!=1:
                            raise ValueError("unexpected existing native lookup: "+g+"/"+str(i))
                        lid,old_fid,old_status,old_ev,old_meta=existing[0]
                        original=json.loads(old_meta)
                        if (old_fid!=fid or old_status!="candidate" or original.get("status")!="STATIC_TABLE_MATCH"
                            or original.get("item_id")!=i or original.get("item_sprite")!=r["item_sprite"]):
                            raise ValueError("existing native lookup evidence differs: "+str(i))
                        lookup_meta["prior_lookup"]={"status":old_status,"evidence":old_ev,"metadata":original}
                        db.execute("UPDATE resource_lookup SET status=?,evidence=?,metadata=? WHERE id=?",
                                   (STATUS[grade],evidence,j(lookup_meta),lid))
                        reused+=1
                    else:
                        db.execute("INSERT INTO resource_lookup(source_id,namespace,kind,business_key,variant,file_id,status,evidence,metadata) VALUES (?,?,?,?,?,?,?,?,?)",
                            (g,g+".NativeItemID","item",str(i),"",fid,STATUS[grade],evidence,j(lookup_meta)))
                        inserted+=1
                db.execute("INSERT INTO native_item_image_evidence VALUES (?,?,?,?,?,?)",(g,i,grade,fid,native_path or "",j(ev)))
            for n in names:
                g=n["game"]
                if (n["version"],n["source_revision"])!=src[g] or n["status"]!="static_label_match" or not n["display_name"]:raise ValueError("name provenance")
                db.execute("INSERT INTO native_item_name VALUES (?,?,?,?,?)",(g,n["item_id"],n["language"],n["display_name"],j(n)))
            counts=dict(db.execute("SELECT mapping_grade,count(*) FROM native_item GROUP BY mapping_grade"))
            expected={"static_table_match":2326,"candidate_zero_pad":307,"static_equivalent_placeholder":14,"placeholder":644}
            if counts!=expected or len(names)!=26655:raise ValueError(("coverage",counts,len(names)))
            if dict(db.execute("SELECT source_id,count(*) FROM asset_file GROUP BY source_id"))!=before:raise ValueError("asset mutation")
            if (reused,inserted)!=(964,1683) or db.execute("SELECT count(*) FROM resource_lookup").fetchone()[0]!=before_l+inserted:raise ValueError("lookup count")
            db.execute("INSERT INTO catalog_meta VALUES ('native_item_schema','1')")
            db.execute("INSERT INTO catalog_meta VALUES ('native_item_base_sha256',?)",(BASE_SHA,))
            if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchall():raise ValueError("database integrity")
            result={"asset_files":sum(before.values()),"sources":before,"native_item_rows":3291,"native_names":len(names),"mapping_grades":counts,"total_native_image_lookups":2647,"new_image_lookups":inserted,"reused_image_lookups":reused,"runtime_verified":False,"base_sha256":BASE_SHA}
        tmp.replace(out)
        return result
    finally:tmp.unlink(missing_ok=True)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("base","native","namespace","assets","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(build(a.base,a.native,a.namespace,a.assets,a.out),ensure_ascii=False,indent=2))
if __name__=="__main__":main()
