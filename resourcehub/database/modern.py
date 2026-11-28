"""Extend a verified V2 catalog with original image packages and source-scoped evidence.
No numeric-only native-to-PKHeX crosswalk is promoted to verified.
"""
import argparse
import hashlib
import json
import shutil
import sqlite3
import struct
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile
from resourcehub.catalog import ROOT
from resourcehub.database.unified import load, safe_path, compact

LGPE_TYPE_NAMES=("一般","格斗","飞行","毒","地面","岩石","虫","幽灵","钢","火","水","草","电","超能力","冰","龙","恶","妖精")
LGPE_LOCALES={"jpn":"ja","eng":"en","fre":"fr","ger":"de","ita":"it","kor":"ko","sch":"zh-Hans","spa":"es","tch":"zh-Hant"}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def lines(path):
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip(): yield json.loads(line)

def package_specs():
    return {x["game"]:x for x in load(ROOT/"catalog/modern_image_sources.json")["sources"]}

def png_size(path):
    with path.open("rb") as f: b=f.read(24)
    if len(b)!=24 or b[:8]!=b"\x89PNG\r\n\x1a\n" or b[12:16]!=b"IHDR": raise ValueError("invalid PNG: "+str(path))
    w,h=struct.unpack(">II",b[16:])
    if not w or not h: raise ValueError("invalid dimensions")
    return w,h

def verify_package(folder,specs):
    m=load(folder/"manifest.json")
    spec=specs[m["game"]]
    if m["schema_version"]!=1 or m["version"]!=spec["version"] or m["source_revision"]!=spec["revision"] or m["repository"]!=spec["repository"] or m["group"] not in spec["groups"]:
        raise ValueError("unexpected package identity")
    rows=load(folder/"_index/files.json")
    if not rows or len(rows)!=m["files"]: raise ValueError("package count mismatch")
    seen=set()
    for r in rows:
        rel=r["path"]
        if not rel.startswith("png/") or not rel.endswith(".png") or rel in seen: raise ValueError("bad or duplicate PNG path")
        seen.add(rel)
        p=safe_path(folder,rel)
        if not p.is_file() or p.stat().st_size!=r["byte_size"] or digest(p)!=r["sha256"] or png_size(p)!=(r["width"],r["height"]):
            raise ValueError("PNG verification failed: "+rel)
    actual={p.relative_to(folder).as_posix() for p in (folder/"png").rglob("*.png")}
    if actual!=seen or len({r["sha256"] for r in rows})!=m["unique_hashes"]: raise ValueError("inventory/hash count mismatch")
    evidence={}
    for name,sha in m["evidence_hashes"].items():
        if "/" in name or "\\" in name: raise ValueError("unsafe evidence name")
        path=safe_path(folder,"_evidence/"+name)
        if digest(path)!=sha: raise ValueError("evidence hash mismatch")
        evidence[name]=path
    return m,rows,evidence

def ingest(db,folder,m,rows,evidence):
    game,version,group=m["game"],m["version"],m["group"]
    prefix=f"{game}/{version}"
    identity=(game,version,m["source_revision"],prefix)
    db.execute("INSERT OR IGNORE INTO catalog_source VALUES (?,?,?,?)",identity)
    if db.execute("SELECT * FROM catalog_source WHERE id=?",(game,)).fetchone()!=identity: raise ValueError("inconsistent game source")
    db.execute("INSERT INTO modern_package VALUES (?,?,?,?,?)",(game,group,m["source_revision"],len(rows),compact(m)))
    files={}
    for r in rows:
        content=(r["sha256"],r["byte_size"],r["width"],r["height"])
        db.execute("INSERT OR IGNORE INTO content_asset VALUES (?,?,?,?)",content)
        if db.execute("SELECT sha256,byte_size,width,height FROM content_asset WHERE sha256=?",(r["sha256"],)).fetchone()!=content: raise ValueError("inconsistent asset metadata")
        path=group+"/"+r["path"]
        c=db.execute("INSERT INTO asset_file(source_id,relative_path,source_path,sha256,category,usage,status) VALUES (?,?,?,?,?,?,?)",(game,prefix+"/"+path,path,r["sha256"],"unclassified","unclassified","native_texture_candidate"))
        files[r["path"]]=(c.lastrowid,r)
    counts=Counter()
    def get_evidence(suffix):
        matches=[p for name,p in evidence.items() if name==suffix or name.endswith("-"+suffix)]
        if len(matches)!=1: raise ValueError("missing or ambiguous evidence: "+suffix)
        return matches[0]
    def bind(path,namespace,kind,key,variant,row,ev,*,status="candidate",category=None,usage=None):
        if path not in files: raise ValueError("evidence references absent PNG: "+path)
        fid,r=files[path]
        if row.get("width") is not None and row.get("height") is not None and (row["width"],row["height"])!=(r["width"],r["height"]):
            raise ValueError("evidence dimension mismatch")
        if category:
            current=db.execute("SELECT category FROM asset_file WHERE id=?",(fid,)).fetchone()[0]
            category=category if current in ("unclassified",category) else "mixed"
            db.execute("UPDATE asset_file SET category=?,usage=? WHERE id=?",(category,usage or category,fid))
        # Same file may carry multiple logical aliases; preserve all evidence rows even when alias repeats.
        cur=db.execute("INSERT OR IGNORE INTO resource_lookup(source_id,namespace,kind,business_key,variant,file_id,status,evidence,metadata) VALUES (?,?,?,?,?,?,?,?,?)",(game,namespace,kind,str(key),variant,fid,status,ev,compact(row)))
        db.execute("INSERT INTO modern_evidence(file_id,namespace,business_key,variant,record) VALUES (?,?,?,?,?)",(fid,namespace,str(key),variant,compact(row)))
        counts["evidence_rows"]+=1
        counts["lookup_rows"]+=cur.rowcount
    for path,(_,r) in files.items():
        bind(path,game+".ExportPath","resource_key",group+"/"+path,"",r,"_index/files.json",status="verified")
    linked=set()
    if game=="LGPE":
        records=load(get_evidence("core-icon-database.json"))["records"]
        validation=load(get_evidence("core-icon-validation.json"))
        report={(c["group"],t["name"]):t for c in validation["cases"] for t in c["textures"]}
        for r in records:
            path=f'png/{r["group"]}/{r["name"]}.png'
            t=report[(r["group"],r["name"])]
            if t["status"]!="PNG_ROUNDTRIP_OK" or t["png_sha256"]!=files[path][1]["sha256"]: raise ValueError("LGPE evidence mismatch")
            kind=r["group"] if r["group"] in ("pokemon","item") else "type"
            bind(path,"LGPE.ResourceKey",kind,r["key"],r["group"],r,"core-icon-database.json",status="verified",category=kind,usage="box_icon" if kind=="pokemon" else "icon")
            if "species_candidate" in r:
                bind(path,"LGPE.PokemonResourceCandidate","pokemon",compact([r["species_candidate"],r["form_candidate"],r["gender_symbol"],r["palette_symbol"]]),"box_icon",r,"core-icon-database.json")
            elif "item_id_candidate" in r:
                bind(path,"LGPE.ItemResourceCandidate","item",r["item_id_candidate"],"",r,"core-icon-database.json")
            elif "icon_index" in r:
                index=r["icon_index"]
                usage="label" if r["text_variant"] else "symbol"
                bind(path,"LGPE.TypeDisplayIndex","type",index,r["group"]+":"+usage,r,"core-icon-database.json",status="verified")
                if not 0<=index<18 or r["name_zh"]!=LGPE_TYPE_NAMES[index] or r["name_message_id"]!=f"TYPENAME_{index+(index>=9):03d}":
                    raise ValueError("LGPE type semantic crosswalk changed")
                bind(path,"MoveType","type",index,LGPE_LOCALES[r["group"]]+":"+usage,r,"PKHeX MoveType.cs + LGPE typename.json + core-icon-database.json",status="verified_crosswalk")
            linked.add(path)
    elif game=="BDSP":
        for r in load(get_evidence("bdsp_image_lookup.json")):
            if r["status"]!="validated_png" or not r["output"].startswith("images/"): raise ValueError("BDSP evidence status/path")
            path="png/"+r["output"][len("images/"):]
            key=compact([r["source"],r["serialized"],r["path_id"]])
            bind(path,"BDSP.UnityObject","pokemon",key,r["type"],r,"bdsp_image_lookup.json",status="verified",category="pokemon",usage="native_image")
            bind(path,"BDSP.NativeImageCandidate","pokemon",compact([r["species_candidate"],r["field_a"],r["field_b"],r["field_c"],r["kind"]]),r["type"],r,"bdsp_image_lookup.json")
            linked.add(path)
    elif game=="SV":
        summary=load(get_evidence("summary.json"))
        if summary["group"]!=group or not summary["complete"]: raise ValueError("incomplete SV batch")
        for r in lines(get_evidence("textures.jsonl")):
            if r["status"]!="PNG_STRUCTURE_VERIFIED": continue
            path=r["output_path"]
            if path not in files or r.get("sha256","").lower()!=files[path][1]["sha256"]: raise ValueError("SV image hash mismatch")
            kind={"pokemon":"pokemon","items":"item","ribbons":"ribbon_mark"}[group]
            bind(path,"SV.TextureOutput",kind,path,"",r,"textures.jsonl",status="verified",category=kind,usage="native_texture")
            linked.add(path)
    elif game=="ZA":
        for r in lines(get_evidence("texture.jsonl")):
            if not r.get("png_path"): continue
            path="png/"+r["png_path"]
            key=compact([r["blob"],r["member_index"],r["texture_index"]])
            bind(path,"ZA.NativeTexture","resource_key",key,"",r,"texture.jsonl",status="verified",category=r["category"],usage="native_texture")
            linked.add(path)
    elif game=="SWSH":
        assets={}
        for r in lines(get_evidence("assets.jsonl")):
            if not r.get("local_png"): continue
            path=r["local_png"]
            assets[r["asset_id"]]=path
            bind(path,"SWSH.NativeTexture","resource_key",r["asset_id"],"",r,"assets.jsonl",status="verified",category=r["category"],usage="native_texture")
            linked.add(path)
        for r in lines(get_evidence("semantic_links.jsonl")):
            if r["asset_id"] not in assets: continue
            path=assets[r["asset_id"]]
            if r["kind"]=="item_sprite":
                bind(path,"SWSH.NativeItemID","item",r["item_id"],"",r,"semantic_links.jsonl")
            else:
                bind(path,"SWSH.SemanticCandidate",r["kind"],compact({k:v for k,v in r.items() if k not in ("asset_id","status")}),"",r,"semantic_links.jsonl")
    if linked!=set(files): raise ValueError(f"{game}/{group}: {len(set(files)-linked)} files without native evidence")
    return {"game":game,"group":group,"files":len(files),"native_evidence_coverage":len(linked),**counts}

def extend(database,assets,output,*,allow_partial=False):
    database,assets,output=Path(database).resolve(),Path(assets).resolve(),Path(output).resolve()
    if output.exists() or assets in output.parents: raise ValueError("output must be a new database outside assets")
    specs=package_specs()
    packages=[]
    for game,spec in specs.items():
        for group in spec["groups"]:
            folder=assets/game/spec["version"]/group
            if folder.is_dir():
                packages.append((folder,*verify_package(folder,specs)))
    expected={(g,group) for g,s in specs.items() for group in s["groups"]}
    actual={(m["game"],m["group"]) for _,m,_,_ in packages}
    if not packages or (actual!=expected and not allow_partial): raise ValueError("missing modern packages; use explicit --allow-partial for development")
    output.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=output.parent,suffix=".sqlite",delete=False) as h: tmp=Path(h.name)
    try:
        with closing(sqlite3.connect(database.as_uri()+"?mode=ro",uri=True)) as src, closing(sqlite3.connect(tmp)) as db:
            if src.execute("PRAGMA user_version").fetchone()[0]!=2: raise ValueError("expected V2 base")
            src.backup(db)
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                db.execute("CREATE TABLE modern_package(source_id TEXT REFERENCES catalog_source(id),group_id TEXT,source_revision TEXT,file_count INTEGER,manifest TEXT,PRIMARY KEY(source_id,group_id))")
                db.execute("CREATE TABLE modern_evidence(id INTEGER PRIMARY KEY,file_id INTEGER REFERENCES asset_file(id),namespace TEXT,business_key TEXT,variant TEXT,record TEXT)")
                db.execute("CREATE INDEX modern_evidence_file ON modern_evidence(file_id)")
                reports=[ingest(db,*p) for p in packages]
                db.execute("INSERT INTO catalog_meta VALUES ('modern_package_status',?)",("complete" if actual==expected else "partial",))
                if db.execute("PRAGMA foreign_key_check").fetchone() or db.execute("PRAGMA integrity_check").fetchone()[0]!="ok": raise ValueError("integrity failure")
                report={"schema_version":2,"packages":reports,"missing_packages":sorted([list(x) for x in expected-actual]),"files":dict(db.execute("SELECT source_id,COUNT(*) FROM asset_file GROUP BY source_id")),"unique_content":db.execute("SELECT COUNT(*) FROM content_asset").fetchone()[0],"lookup_rows":db.execute("SELECT COUNT(*) FROM resource_lookup").fetchone()[0],"verified_new_pkhex_crosswalk":db.execute("SELECT COUNT(*) FROM resource_lookup WHERE source_id NOT IN ('PKHEX','HOME') AND status='verified_crosswalk'").fetchone()[0]}
        tmp.replace(output)
    finally: tmp.unlink(missing_ok=True)
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--db",required=True);p.add_argument("--assets",required=True);p.add_argument("--out",required=True)
    p.add_argument("--allow-partial",action="store_true")
    a=p.parse_args()
    print(json.dumps(extend(a.db,a.assets,a.out,allow_partial=a.allow_partial),ensure_ascii=False,indent=2))
if __name__=="__main__":main()
