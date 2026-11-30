"""Build a metadata-only multi-game music resource catalog from pinned inventories."""
import argparse
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path, PurePosixPath

ROOT=Path(__file__).resolve().parents[1]

def load_catalog(catalog):
    def read(name):
        return json.loads((catalog/name).read_text(encoding="utf-8"))
    sources=read("audio_sources.json")["sources"]
    scope={}
    for s in sources:
        key=(s["game"],s["version"],s["repository"],s["revision"])
        if key in scope:
            raise ValueError("duplicate source scope")
        scope[key]=s
    media=[]
    seen=set()
    for filename, classification in (("audio_lgpe_bgm_allowlist.json","bgm_declared"),
                                     ("audio_bdsp_loose_inventory.json","unclassified_audio")):
        doc=read(filename)
        key=tuple(doc[k] for k in ("game","version","repository","revision"))
        if key not in scope:
            raise ValueError("inventory source scope mismatch")
        for e in doc["entries"]:
            rel=PurePosixPath(e["path"])
            if (rel.is_absolute() or ".." in rel.parts or "\\" in e["path"] or ":" in e["path"]
                    or not re.fullmatch(r"[0-9]+",e["media_id"]) or rel.name!=e["media_id"]+".wem"
                    or not 0<=int(e["media_id"])<=0xffffffff
                    or not re.fullmatch(r"[0-9a-f]{40}",e["git_blob"]) or e["size"]<=0):
                raise ValueError("invalid media inventory entry")
            identity=(*key,e["path"])
            if identity in seen:
                raise ValueError("duplicate source path")
            seen.add(identity)
            media.append(dict(game=key[0],version=key[1],repository=key[2],revision=key[3],
                              **e,classification=classification,evidence_file=filename,
                              payload_status="not_converted",publication_status="not_authorized"))
    media.sort(key=lambda r:(r["game"],r["revision"],int(r["media_id"]),r["path"]))
    return dict(schema_version=1,scope="pinned metadata only",sources=sources,media=media)

def write_catalog(doc,out):
    out.mkdir(parents=True,exist_ok=True)
    (out/"music_resource_catalog.json").write_text(json.dumps(doc,indent=2)+"\n",encoding="utf-8")
    with closing(sqlite3.connect(out/"music_resource_catalog.sqlite")) as db,db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("DROP TABLE IF EXISTS media")
        db.execute("DROP TABLE IF EXISTS source")
        db.execute("""CREATE TABLE source(game TEXT, version TEXT, repository TEXT, revision TEXT,
                   record_json TEXT NOT NULL, PRIMARY KEY(game,version,repository,revision))""")
        db.execute("""CREATE TABLE media(game TEXT, version TEXT, repository TEXT, revision TEXT,
                   path TEXT, media_id INTEGER NOT NULL, size INTEGER NOT NULL, git_blob TEXT NOT NULL,
                   classification TEXT NOT NULL, record_json TEXT NOT NULL,
                   PRIMARY KEY(game,version,repository,revision,path),
                   FOREIGN KEY(game,version,repository,revision) REFERENCES source)""")
        db.executemany("INSERT INTO source VALUES (?,?,?,?,?)",
                       [tuple(s[k] for k in ("game","version","repository","revision"))+(json.dumps(s),)
                        for s in doc["sources"]])
        db.executemany("INSERT INTO media VALUES (?,?,?,?,?,?,?,?,?,?)",
                       [tuple(m[k] for k in ("game","version","repository","revision","path"))+
                        (int(m["media_id"]),m["size"],m["git_blob"],m["classification"],json.dumps(m))
                        for m in doc["media"]])
        db.execute("CREATE INDEX ix_media_native ON media(game,revision,media_id)")
        db.execute("CREATE INDEX ix_media_blob ON media(git_blob)")
        if db.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("foreign key failure")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog",type=Path,default=ROOT/"catalog")
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    doc=load_catalog(args.catalog)
    write_catalog(doc,args.out)
    print(json.dumps(dict(sources=len(doc["sources"]),media=len(doc["media"]),
                          bgm_declared=sum(m["classification"]=="bgm_declared" for m in doc["media"]))))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
