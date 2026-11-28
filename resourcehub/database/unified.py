"""Build a read-only runtime catalog from the actual pinned asset checkout.
V2 is a separate generated database, not an in-place migration of V1.
"""
import hashlib
import json
import re
import sqlite3
import subprocess
from collections import Counter
from contextlib import closing
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from resourcehub.catalog import ROOT

IMAGE_EXT={".png",".gif",".bmp",".jpg",".jpeg",".ico",".webp",".svg"}
TYPE_STEMS=("normal","kakutou","hikou","doku","jimen","iwa","mushi","ghost","hagane","honoo","mizu","kusa","denki","esper","koori","dragon","aku","yousei")
LANGUAGE_STEMS={1:"jpn",2:"eng",3:"fra",4:"ita",5:"ger",7:"spa",8:"kor",9:"chs",10:"cht",11:"ltm"}

def compact(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))

def safe_path(root,rel):
    p=PurePosixPath(rel)
    if not rel or p.is_absolute() or ".." in p.parts or "\\" in rel or ":" in rel or str(p)!=rel:
        raise ValueError("unsafe resource path: "+rel)
    root=Path(root).resolve()
    dest=(root/Path(*p.parts)).resolve()
    if root not in dest.parents:
        raise ValueError("resource escapes root: "+rel)
    return dest

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def create_schema(db):
    db.executescript((ROOT/"schemas/database/002_unified_catalog.sql").read_text(encoding="utf-8"))

def ingest_source(db,root,spec):
    source=spec["id"]
    prefix=spec["prefix"]
    folder=safe_path(root,prefix)
    index=folder/"_index"
    report=load(index/"manifest.json")
    if report["source_commit"]!=spec["revision"]:
        raise ValueError("source revision mismatch: "+source)
    rows=load(index/("files.json" if source=="PKHEX" else "home_images.json"))
    if len(rows)!=spec["count"] or len({r["path"] for r in rows})!=len(rows):
        raise ValueError("source file count mismatch: "+source)
    db.execute("INSERT INTO catalog_source VALUES (?,?,?,?)",(source,spec["version"],spec["revision"],prefix))
    file_ids={}
    for r in rows:
        rel=r["path"]
        path=safe_path(folder,rel)
        data=path.read_bytes()
        if len(data)!=r["byte_size"] or hashlib.sha256(data).hexdigest()!=r["sha256"]:
            raise ValueError("image hash mismatch: "+prefix+"/"+rel)
        if path.suffix.lower() not in IMAGE_EXT:
            raise ValueError("not an image: "+rel)
        asset=(r["sha256"],r["byte_size"],r["width"],r["height"])
        db.execute("INSERT OR IGNORE INTO content_asset VALUES (?,?,?,?)",asset)
        if db.execute("SELECT sha256,byte_size,width,height FROM content_asset WHERE sha256=?",(r["sha256"],)).fetchone()!=asset:
            raise ValueError("inconsistent content metadata")
        category=r.get("category",r.get("usage","ui"))
        usage=r.get("usage",category)
        if source=="PKHEX" and category=="pokemon":
            usage="mugshot" if "Legends Arceus" in rel else "box_icon"
        cur=db.execute("INSERT INTO asset_file(source_id,relative_path,source_path,sha256,category,usage,status) VALUES (?,?,?,?,?,?,?)",(source,prefix+"/"+rel,rel,r["sha256"],category,usage,r.get("status","indexed")))
        file_ids[rel]=cur.lastrowid
    actual={p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXT and "_index" not in p.relative_to(folder).parts and "_notices" not in p.relative_to(folder).parts}
    if actual!=set(file_ids):
        raise ValueError(f"image inventory differs: {source} extra={len(actual-set(file_ids))} missing={len(set(file_ids)-actual)}")
    def add(namespace,kind,key,variant,path,status,evidence,metadata):
        db.execute("INSERT INTO resource_lookup(source_id,namespace,kind,business_key,variant,file_id,status,evidence,metadata) VALUES (?,?,?,?,?,?,?,?,?)",(source,namespace,kind,str(key),variant,file_ids[path],status,evidence,compact(metadata)))
    if source=="PKHEX":
        aliases={}
        for r in load(index/"aliases.json"):
            identity=(r["project"],r["resource_key"])
            if identity in aliases: raise ValueError("duplicate alias")
            aliases[identity]=r["path"]
            add("ResX:"+r["project"],"resource_key",r["resource_key"],"",r["path"],r["status"],r["resx"],r)
        for name,ns in (("business_aliases",""),("sprite_candidates","PKHeX.SpriteCandidate"),("special_sprites","PKHeX.SpecialSprite")):
            for r in load(index/(name+".json")):
                rel=aliases[(r["project"],r["resource_key"])]
                if name=="business_aliases":
                    add(r["namespace"],r["kind"],r["id"],r["variant"],rel,r["status"],r["source"],r)
                else:
                    add(ns,"pokemon",r["resource_key"],"",rel,r["status"],"ResX:"+r["project"],r)
        if len(aliases)!=len(rows):
            raise ValueError("PKHeX alias coverage mismatch")
    elif source=="HOME":
        for r in load(index/"home_selectors.json"):
            add("HOME.PokemonSelector","pokemon",compact(r["selector"]),r["usage"],r["path"],r["status"],"core/resource_core.json",r)
        aux=load(index/"home_auxiliary.json")
        for r in aux:
            add(r["namespace"],r["category"],r["native_key"],r["variant"],r["path"],r["status"],r["evidence"],r)
        # Explicit semantic crosswalk, validated against pinned source names. Not a generic
        # numerical equality rule; applies only to these modern domains.
        types=[r for r in aux if r["namespace"]=="HOME.NativeTypeDisplayIndex"]
        jp=[r for r in types if r["variant"]=="JPN:symbol"]
        expected={str(i):f"typeIcon_{i:02}_{stem}_00^q" for i,stem in enumerate(TYPE_STEMS)}
        if {r["native_key"]:r["raw_name"] for r in jp}!=expected or len(types)!=360:
            raise ValueError("HOME type semantics changed")
        for r in types:
            add("MoveType","type",r["native_key"],r["variant"],r["path"],"verified_crosswalk","PKHeX MoveType.cs + HOME core/types/index.json (18 reviewed type names)",r)
        languages=[r for r in aux if r["namespace"]=="HOME.PokemonLanguageId"]
        if {int(r["native_key"]):r["raw_name"] for r in languages}!={i:f"icon_lang_{stem}_00^q" for i,stem in LANGUAGE_STEMS.items()}:
            raise ValueError("HOME language semantics changed")
        for r in languages:
            add("LanguageID","language",r["native_key"],"",r["path"],"verified_crosswalk","PKHeX LanguageID.cs + HOME native_icons.rs (10 reviewed language names)",r)
    else:
        raise ValueError("unsupported source importer: "+source)
    return len(rows)

def build_snapshot(checkout,output):
    checkout=Path(checkout).resolve()
    output=Path(output).resolve()
    lock=load(ROOT/"catalog/asset_snapshot.json")
    actual=subprocess.check_output(["git","-C",str(checkout),"rev-parse","HEAD"],text=True).strip()
    if actual!=lock["commit"]:
        raise ValueError("asset checkout commit mismatch")
    root=safe_path(checkout,lock["root"])
    if root==output or root in output.parents:
        raise ValueError("database must be outside image root")
    manifest=load(root/"manifest.json")
    expected={s["id"]:s["revision"] for s in lock["sources"]}
    if manifest["status"]!="byte_verified" or manifest["source_commits"]!=expected or manifest["total"]!=sum(s["count"] for s in lock["sources"]):
        raise ValueError("snapshot manifest mismatch")
    if output.exists(): raise FileExistsError(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=output.parent,suffix=".sqlite",delete=False) as handle:
        tmp=Path(handle.name)
    try:
        with closing(sqlite3.connect(tmp)) as db:
            create_schema(db)
            with db:
                db.execute("INSERT INTO catalog_meta VALUES ('snapshot_commit',?)",(actual,))
                counts={s["id"]:ingest_source(db,root,s) for s in lock["sources"]}
                if db.execute("PRAGMA foreign_key_check").fetchone() or db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                    raise ValueError("database integrity failure")
                report={"schema_version":2,"snapshot_commit":actual,"files":counts,
                        "unique_content":db.execute("SELECT COUNT(*) FROM content_asset").fetchone()[0],
                        "lookup_rows":db.execute("SELECT COUNT(*) FROM resource_lookup").fetchone()[0],
                        "quarantined_files":db.execute("SELECT COUNT(*) FROM asset_file WHERE status='quarantined_dimension'").fetchone()[0],
                        "crosswalk_rows":db.execute("SELECT COUNT(*) FROM resource_lookup WHERE status='verified_crosswalk'").fetchone()[0]}
        tmp.replace(output)
    finally:
        tmp.unlink(missing_ok=True)
    return report
