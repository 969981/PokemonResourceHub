"""Build an additive nine-source V2 catalog; never mutate the eight-source input."""
import argparse
import csv
import hashlib
import json
import shutil
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile
from resourcehub.database.unified import safe_path, compact
from resourcehub.database.pokopia_identity import add_identity
from resourcehub.database.pokopia_standard import add_standard
from resourcehub.database.pokopia_recovery import add_recovery
from resourcehub.database.pokopia_variants import add_variants
from resourcehub.database.pokopia_remaining_variants import add_remaining_variants
from resourcehub.database.pokopia_locales import add_locales

SOURCE = "POKOPIA"
VERSION = "2.0.1"
REV = "b6e9bdb390a7e50657e425436b4c50f5fe301db7"
BASE_TAG = "eight-source-catalog-ec01b73a58d0"
OLD = {"HOME","PKHEX","LGPE","SWSH","BDSP","LA","SV","ZA"}
PREFIX = SOURCE+"/"+VERSION
UP = "UnPack/2.0.1/Resources"
LOCALES = ("jp","en","fr","it","de","es","zht","ko","zhs")
KINDS = {"items":"item","pokemon":"pokemon","villagers":"villager","skills":"skill","reactions":"reaction","ui_textures":"ui"}

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def csvrows(p):
    with p.open(encoding="utf-8-sig",newline="") as f:
        yield from csv.DictReader(f)

def githead(p):
    return subprocess.check_output(["git","-C",str(p),"rev-parse","HEAD"],text=True).strip()

def counts(db):
    return dict(db.execute("SELECT source_id,count(*) FROM asset_file GROUP BY source_id"))

def schema(db):
    db.executescript("""
    CREATE TABLE pokopia_evidence(path TEXT PRIMARY KEY,sha256 TEXT NOT NULL);
    CREATE TABLE pokopia_entity(kind TEXT NOT NULL,native_id INTEGER NOT NULL,name_index INTEGER,
      evidence_grade TEXT NOT NULL,record_json TEXT NOT NULL,PRIMARY KEY(kind,native_id));
    CREATE TABLE pokopia_name(kind TEXT NOT NULL,native_id INTEGER NOT NULL,locale TEXT NOT NULL,
      text TEXT NOT NULL,PRIMARY KEY(kind,native_id,locale),
      FOREIGN KEY(kind,native_id) REFERENCES pokopia_entity(kind,native_id));
    CREATE TABLE pokopia_text_table(entry INTEGER PRIMARY KEY,group_start INTEGER,locale TEXT NOT NULL,
      locale_status TEXT NOT NULL,source_sha256 TEXT NOT NULL,record_count INTEGER NOT NULL,
      forms_per_record INTEGER NOT NULL,metadata_json TEXT NOT NULL);
    CREATE TABLE pokopia_text(entry INTEGER NOT NULL,text_id INTEGER NOT NULL,form_index INTEGER NOT NULL,
      text TEXT NOT NULL,byte_offset INTEGER,raw_metadata_json TEXT NOT NULL,
      PRIMARY KEY(entry,text_id,form_index),FOREIGN KEY(entry) REFERENCES pokopia_text_table(entry));
    CREATE TABLE pokopia_reference(kind TEXT NOT NULL,reference_id TEXT NOT NULL,file_id INTEGER NOT NULL,
      evidence_grade TEXT NOT NULL,metadata_json TEXT NOT NULL,
      PRIMARY KEY(kind,reference_id,file_id),FOREIGN KEY(file_id) REFERENCES asset_file(id));
    CREATE INDEX pokopia_name_locale ON pokopia_name(kind,locale,text);
    CREATE INDEX pokopia_text_group ON pokopia_text_table(group_start,locale);
    """)

def add_images(db,assets):
    folder=safe_path(assets,PREFIX)
    m=read(folder/"manifest.json")
    rows=read(folder/"files.json")
    assert m["source_revision"]==REV and m["game"]==SOURCE and m["version"]==VERSION
    assert len(rows)==m["files"] and len({r["path"] for r in rows})==len(rows)
    assert {p.relative_to(folder).as_posix() for p in (folder/"png").rglob("*.png")}=={r["path"] for r in rows}
    db.execute("INSERT INTO catalog_source VALUES (?,?,?,?)",(SOURCE,VERSION,REV,PREFIX))
    files={}
    for r in rows:
        rel=r["path"]; p=safe_path(folder,rel)
        assert p.stat().st_size==r["byte_size"] and sha(p)==r["sha256"]
        asset=(r["sha256"],r["byte_size"],r["width"],r["height"])
        db.execute("INSERT OR IGNORE INTO content_asset VALUES (?,?,?,?)",asset)
        assert db.execute("SELECT sha256,byte_size,width,height FROM content_asset WHERE sha256=?",(asset[0],)).fetchone()==asset
        kind=KINDS[r["category"]]
        fid=db.execute("INSERT INTO asset_file(source_id,relative_path,source_path,sha256,category,usage,status) VALUES (?,?,?,?,?,?,?)",
            (SOURCE,PREFIX+"/"+rel,r["source_path"],asset[0],kind,"native_texture","native_texture_candidate")).lastrowid
        assert r["source_path"] not in files
        files[r["source_path"]]=fid
        db.execute("INSERT INTO resource_lookup(source_id,namespace,kind,business_key,variant,file_id,status,evidence,metadata) VALUES (?,?,?,?,?,?,?,?,?)",
            (SOURCE,"POKOPIA.NativePath",kind,r["source_path"],"",fid,"candidate","pinned native PNG path; semantic identity not implied",compact(r)))
    for e in m["evidence"]:
        p=safe_path(folder,e["path"])
        assert sha(p)==e["sha256"]
        db.execute("INSERT INTO pokopia_evidence VALUES (?,?)",(e["source_path"],e["sha256"]))
    return m, files

def entity(db,kind,id,index,grade,row):
    db.execute("INSERT INTO pokopia_entity VALUES (?,?,?,?,?)",(kind,id,index,grade,compact(row)))
    db.executemany("INSERT INTO pokopia_name VALUES (?,?,?,?)",[(kind,id,l,row[l]) for l in LOCALES])

def add_business(db,root,files):
    item=root/"Items/Native_2.0.1"
    raw={int(r["item_id"]):r for r in csvrows(item/"native_item_raw_fields.csv")}
    assert len(raw)==4600 and set(raw)==set(range(4600))
    for row in csvrows(item/"native_item_catalog.csv"):
        id=int(row["item_id"]); idx=int(row["native_name_index"])
        assert idx==int(raw[id]["native_name_index_u16_at_0x22"])
        entity(db,"item",id,idx,"NATIVE_NAME_INDEX_0x22",{**raw[id],**row})
    assert db.execute("SELECT count(*) FROM pokopia_entity WHERE kind='item'").fetchone()[0]==4600
    for row in csvrows(root/"Localization/M8/native_role_text_refs.csv"):
        kind={"Reactions":"reaction","Skills":"skill"}[row["category"]]
        id=int(row["entity_id"])
        assert id==int(row["target_text_id"])
        entity(db,kind,id,id,row["evidence_grade"],row)
    for kind,n in (("reaction",128),("skill",61)):
        assert db.execute("SELECT count(*) FROM pokopia_entity WHERE kind=?",(kind,)).fetchone()[0]==n
    for row in csvrows(item/"native_icon_complete_catalog.csv"):
        for variant,col in (("primary","primary_atlas_png"),("extra272","extra272_png"),("extra14","extra14_png")):
            path=row.get(col)
            if not path: continue
            fid=files[path]
            db.execute("INSERT INTO resource_lookup(source_id,namespace,kind,business_key,variant,file_id,status,evidence,metadata) VALUES (?,?,?,?,?,?,?,?,?)",
                (SOURCE,"POKOPIA.ItemID","item",row["item_id"],variant,fid,"candidate",row["source_evidence_status"],compact(row)))
    for domain,kind in (("Villagers","villager"),("Skills","skill"),("Reactions","reaction")):
        for row in csvrows(root/domain/"Native_2.0.1/native_icon_crosswalk.csv"):
            path=row.get("native_export_png") or row.get("native_png")
            if not path or path not in files: continue
            db.execute("INSERT OR IGNORE INTO pokopia_reference VALUES (?,?,?,?,?)",(kind,row["reference_sprite_id"],files[path],row["status"],compact(row)))
    # Villager portrait/reference IDs remain separate from native game entity IDs.

def add_text(db,root):
    loc=root/"Localization"
    catalog=loc/"TextCatalog/native_text_table_catalog.csv"
    rows=list(csvrows(catalog))
    assert len(rows)==2738
    for r in rows:
        entry=int(r["source_entry"])
        export=r["export_directory"]
        if not export.startswith(UP+"/"): raise ValueError(export)
        folder=safe_path(root,export[len(UP)+1:])
        manifest=read(folder/"manifest.json")
        if "sources" in manifest:
            matches=[(l,v) for l,v in manifest["sources"].items() if int(v["entry"])==entry]
            assert len(matches)==1
            locale,source=matches[0]
            assert source["sha256"]==r["source_sha256"]
            filename=locale+".forms.jsonl"
        else:
            assert int(manifest["entry"])==entry and manifest["source"]["sha256"]==r["source_sha256"]
            locale="UNKNOWN"
            filename=manifest["outputs"]["all_forms_jsonl"]
        grade=r["locale_status"]
        group=r.get("group_start") or r.get("m8_verified_role_start") or None
        # M8 role assignments are explicit and not generic M7 language guesses.
        role=r.get("m8_verified_role_start")
        if role in ("2332","4942"):
            locale=LOCALES[entry-int(role)]
            grade="M8_PINNED_NATIVE_ROLE"
        n=int(r["record_count"]); forms=int(r["forms_per_record"])
        db.execute("INSERT INTO pokopia_text_table VALUES (?,?,?,?,?,?,?,?)",(entry,int(group) if group else None,locale,grade,r["source_sha256"],n,forms,compact(r)))
        seen=0
        with (folder/filename).open(encoding="utf-8-sig") as f:
            for line in f:
                row=json.loads(line)
                assert int(row["text_id"])==seen and len(row["forms"])==forms
                offsets=row["absolute_byte_offsets"]
                assert len(offsets)==forms
                db.executemany("INSERT INTO pokopia_text VALUES (?,?,?,?,?,?)",[(entry,seen,i,t,offsets[i],compact(row["raw_metadata_u32"])) for i,t in enumerate(row["forms"])])
                seen+=1
        assert seen==n,(entry,seen,n)

def build(base,assets,upstream,out):
    base,assets,upstream,out=map(lambda p:Path(p).resolve(),(base,assets,upstream,out))
    assert githead(upstream)==REV
    if out.exists(): raise FileExistsError(out)
    out.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=out.parent,suffix=".sqlite",delete=False) as f: tmp=Path(f.name)
    try:
        shutil.copyfile(base,tmp)
        with closing(sqlite3.connect(tmp)) as db,db:
            db.execute("PRAGMA foreign_keys=ON")
            assert db.execute("PRAGMA user_version").fetchone()[0]==2
            before=counts(db)
            assert set(before)==OLD
            baseline=db.execute("SELECT value FROM catalog_meta WHERE key='eight_source_snapshot_commit'").fetchone()[0]
            assert baseline=="ec01b73a58d00b47f6906882f2a0a83f5afdb4d2"
            for rel,hash,size in db.execute("SELECT relative_path,sha256,byte_size FROM asset_file JOIN content_asset USING(sha256)"):
                p=safe_path(assets,rel)
                assert p.stat().st_size==size and sha(p)==hash
            schema(db)
            m,files=add_images(db,assets)
            root=upstream/UP
            add_business(db,root,files)
            add_text(db,root)
            identity=add_identity(db,root,files,csvrows)
            recovery=add_recovery(db,assets)
            # Recompute final identity counts after supplemental import, not the baseline-only snapshot.
            identity["portrait_status"]=dict(db.execute("SELECT candidate_status,count(*) FROM pokopia_portrait_reference GROUP BY candidate_status"))
            identity["portrait_references_with_published_png"]=db.execute("SELECT count(*) FROM pokopia_portrait_reference WHERE file_id IS NOT NULL").fetchone()[0]
            assert identity["portrait_references_with_published_png"]==(369 if recovery["published"] else 307)
            variants=add_variants(db,assets)
            remaining=add_remaining_variants(db,assets)
            locales=add_locales(db)
            standard=add_standard(db,root,files,csvrows)
            after=counts(db)
            assert {k:v for k,v in after.items() if k!=SOURCE}==before and after[SOURCE]==m["files"]+recovery["paths"]+variants["paths"]+remaining["paths"]
            db.execute("INSERT INTO catalog_meta VALUES (?,?)",("nine_source_base_release",BASE_TAG))
            db.execute("INSERT INTO catalog_meta VALUES (?,?)",("nine_source_snapshot_commit",githead(assets.parent)))
            db.execute("INSERT INTO catalog_meta VALUES (?,?)",("pokopia_identity_schema","1"))
            db.execute("INSERT INTO catalog_meta VALUES (?,?)",("pokopia_standard_schema","5" if locales["published"] else ("4" if remaining["published"] else ("3" if variants["published"] else ("2" if recovery["published"] else "1")))))
            assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            report={"schema_version":2,"sources":after,"base_release":BASE_TAG,"base_snapshot":baseline,"pokopia_revision":REV,"asset_snapshot":githead(assets.parent),"total_files":sum(after.values()),"entities":dict(db.execute("SELECT kind,count(*) FROM pokopia_entity GROUP BY kind")),"text_tables":db.execute("SELECT count(*) FROM pokopia_text_table").fetchone()[0],"text_forms":db.execute("SELECT count(*) FROM pokopia_text").fetchone()[0],"reference_candidates":db.execute("SELECT count(*) FROM pokopia_reference").fetchone()[0],"identity":identity,"recovery":recovery,"variants":variants,"remaining_variants":remaining,"locales":locales,"standard":standard,"coverage":"native verified records plus explicitly marked candidates"}
        tmp.replace(out)
        return report
    finally: tmp.unlink(missing_ok=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("base","assets","upstream","out"): p.add_argument("--"+k,required=True)
    a=p.parse_args()
    print(json.dumps(build(a.base,a.assets,a.upstream,a.out),ensure_ascii=False,indent=2))
