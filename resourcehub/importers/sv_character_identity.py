"""Recover SV native trainer table and localization evidence without inferring IDs."""
import argparse
import collections
import json
import re
import sqlite3
import struct
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path
from resourcehub.importers.sv_native_character_images import verified_source, REVISION
from resourcehub.importers.sv_ui_candidates import digest, write_json

TABLES=("world/data/trainer/trdata/trdata_array","world/data/trainer/trtype/trtype_array",
        "world/data/trainer/trenv/trenv_array","world/data/ui/ymap/yamp_npc_navigation_data/yamp_npc_navigation_data_array")
TEXTS=("trname","trtype","ymap_mission_character","ymap_mission_character_title")
LANGS=("Simp_Chinese","Trad_Chinese","English","French","German","Italian","Spanish","Korean","JPN","JPN_KANJI")

def decode_table(schema, data, flatc, work):
    if schema.read_bytes()[4:8]!=b"BFBS":
        raise ValueError("not a native reflection schema")
    raw=data.read_bytes()
    if len(raw)<12:raise ValueError("truncated native table")
    root=struct.unpack_from("<I",raw)[0]
    if not 4<=root<=len(raw)-4:raise ValueError("invalid root offset")
    vt=root-struct.unpack_from("<i",raw,root)[0]
    if not 4<=vt<=len(raw)-4:raise ValueError("invalid vtable offset")
    size,obj=struct.unpack_from("<HH",raw,vt)
    if size<4 or size%2 or obj<4 or vt+size>len(raw) or root+obj>len(raw):raise ValueError("invalid vtable bounds")
    proc=subprocess.run([str(flatc),"--json","--strict-json","--raw-binary","--defaults-json",
                         "-o",str(work),str(schema),"--",str(data)],
                        capture_output=True,text=True,errors="replace",timeout=120)
    dest=work/(data.stem+".json")
    if proc.returncode or not dest.is_file():raise ValueError("flatc rejected native schema/data: "+proc.stderr[-1500:])
    if dest.stat().st_size>96*1024*1024:raise ValueError("oversized table JSON")
    decoded=json.loads(dest.read_text(encoding="utf-8"))
    if not isinstance(decoded,dict) or not decoded:raise ValueError("empty native root")
    return decoded

def walk(value,path=()):
    if isinstance(value,dict):
        for k,v in value.items():yield from walk(v,(*path,k))
    elif isinstance(value,list):
        for i,v in enumerate(value):yield from walk(v,(*path,i))
    else:yield path,value

def pointer(path):
    return "/"+"/".join(str(x).replace("~","~0").replace("/","~1") for x in path)

def normalized_shape(path):
    return pointer(tuple("*" if isinstance(x,int) else x for x in path))

def image_key(value):
    # Exact resource filename, optionally an explicitly stored path or extension.
    if not isinstance(value,str):return None
    v=value.replace("\\","/").rsplit("/",1)[-1]
    return v[:-5] if v.lower().endswith(".bntx") else v

def link_table(name,doc,images,labels):
    index=collections.defaultdict(list)
    for r in images:
        index[r["resource_token"]].append(r)
    fields=collections.Counter();hits=[];text_hits=[]
    for path,v in walk(doc):
        fields[(normalized_shape(path),type(v).__name__)]+=1
        if not isinstance(v,str) or not v:continue
        k=image_key(v)
        if k in index:
            for r in index[k]:
                hits.append(dict(table=name,field=pointer(path),raw_value=v,
                                 image_key=k,category=r["category"],source_path=r["source_path"],
                                 png_sha256=r["png_sha256"],status="exact_resource_token_candidate"))
        if v in labels:
            text_hits.append(dict(table=name,field=pointer(path),label=v,
                                  namespaces=sorted(labels[v]),status="exact_message_label_candidate"))
    return [dict(table=name,field=k[0],value_type=k[1],count=n) for k,n in sorted(fields.items())],hits,text_hits

def index_db(out,images,texts,hits,text_hits):
    with closing(sqlite3.connect(out/"SVCharacterIdentityCandidates.sqlite")) as db, db:
        db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE image(source_path TEXT PRIMARY KEY,resource_token TEXT NOT NULL,category TEXT NOT NULL,
                           png_sha256 TEXT NOT NULL,character_id TEXT);
        CREATE TABLE localization(namespace TEXT,language TEXT,label TEXT,ordinal INTEGER,text TEXT,
                                  status TEXT,PRIMARY KEY(namespace,language,ordinal));
        CREATE TABLE image_reference(table_name TEXT,field_path TEXT,raw_value TEXT,source_path TEXT REFERENCES image(source_path),
                                     status TEXT,PRIMARY KEY(table_name,field_path,source_path));
        CREATE TABLE message_reference(table_name TEXT,field_path TEXT,label TEXT,namespaces TEXT,status TEXT,
                                       PRIMARY KEY(table_name,field_path,label));
        CREATE INDEX image_key ON image(resource_token);
        CREATE INDEX localization_label ON localization(label,language);
        """)
        for r in images:db.execute("INSERT INTO image VALUES(?,?,?,?,NULL)",(r["source_path"],r["resource_token"],r["category"],r["png_sha256"]))
        for r in texts:db.execute("INSERT INTO localization VALUES(?,?,?,?,?,?)",(r["namespace"],r["language"],r["label"],r["ordinal"],r["text"],r["text_status"]))
        for r in hits:db.execute("INSERT INTO image_reference VALUES(?,?,?,?,?)",(r["table"],r["field"],r["raw_value"],r["source_path"],r["status"]))
        for r in text_hits:db.execute("INSERT INTO message_reference VALUES(?,?,?,?,?)",(r["table"],r["field"],r["label"],json.dumps(r["namespaces"]),r["status"]))
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchall():raise ValueError("SQLite integrity failure")

def run(root,package,flatc,out):
    from scripts.resource_pipeline.SVArchiveCore import inventory,local_path
    from scripts.resource_pipeline.r1_text import join_messages
    rows,conflicts,_=inventory(root)
    if conflicts or len(rows)!=408641 or any(r["status"]!="OK" for r in rows.values()):raise ValueError("inventory drift")
    bypath={r["path"]:r for r in rows.values()}
    manifest=json.loads((package/"manifest.json").read_text(encoding="utf-8"))
    if manifest["source_revision"]!=REVISION or manifest["failures"]:raise ValueError("image package revision mismatch")
    images=[r for r in json.loads((package/"image-index.json").read_text(encoding="utf-8"))
            if r["category"] in ("character_medium","character_small","battle_character_icon")]
    if len(images)!=160 or len({r["source_path"] for r in images})!=160:raise ValueError("image inventory mismatch")
    for r in images:
        if r["png"]!="png/"+r["png_sha256"]+".png" or digest(package/r["png"])!=r["png_sha256"]:raise ValueError("image hash drift")
    out.mkdir(parents=True,exist_ok=False)
    texts=[];labels=collections.defaultdict(set);sources=[];failures=[]
    for lang in LANGS:
        for ns in TEXTS:
            base=f"message/dat/{lang}/common/{ns}"
            try:
                dat,tbl=(verified_source(root,bypath[base+ext],local_path) for ext in (".dat",".tbl"))
                decoded=join_messages(dat,tbl,lang,base)
                for r in decoded["entries"]:
                    texts.append(dict(namespace=ns,language=decoded["language"],language_raw=lang,
                                      dat_sha256=bypath[base+".dat"]["sha256"],tbl_sha256=bypath[base+".tbl"]["sha256"],**r))
                    labels[r["label"]].add(ns)
                sources.append(dict(source=base,kind="localization",records=len(decoded["entries"]),status="decoded",
                                    dat_sha256=bypath[base+".dat"]["sha256"],tbl_sha256=bypath[base+".tbl"]["sha256"]))
            except Exception as exc:failures.append(dict(source=base,error=str(exc)))
    fields=[];hits=[];text_hits=[]
    for base in TABLES:
        try:
            sp,dp=base+".bfbs",base+".bin"
            for p in (sp,dp):verified_source(root,bypath[p],local_path)
            with tempfile.TemporaryDirectory() as tmp:
                doc=decode_table(local_path(root,"virtual",sp),local_path(root,"virtual",dp),flatc,Path(tmp))
            name=Path(base).name
            fs,hs,ts=link_table(name,doc,images,labels)
            fields+=fs;hits+=hs;text_hits+=ts
            write_json(out/(name+".json"),doc)
            sources.append(dict(source=base,kind="native_table",schema_sha256=bypath[sp]["sha256"],
                                native_sha256=bypath[dp]["sha256"],root_fields=list(doc),status="decoded"))
        except Exception as exc:failures.append(dict(source=base,error=str(exc)))
    for file,data in (("field-inventory",fields),("image-references",hits),("message-references",text_hits),
                      ("localization",texts),("source-audit",sources),("failures",failures)):
        write_json(out/(file+".json"),data)
    index_db(out,images,texts,hits,text_hits)
    summary=dict(source_revision=REVISION,character_image_records=len(images),
        native_tables=sum(r["kind"]=="native_table" for r in sources),
        localization_tables=sum(r["kind"]=="localization" for r in sources),
        localization_records=len(texts),exact_image_reference_candidates=len(hits),
        exact_message_reference_candidates=len(text_hits),field_shapes=len(fields),
        failures=len(failures),verified_character_id_mappings=0)
    write_json(out/"manifest.json",summary)
    print(json.dumps(summary,indent=2))
    return 2 if failures else 0

def main():
    p=argparse.ArgumentParser()
    for name in ("root","package","flatc","out"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    return run(a.root.resolve(),a.package.resolve(),a.flatc.resolve(),a.out.resolve())

if __name__=="__main__":raise SystemExit(main())
