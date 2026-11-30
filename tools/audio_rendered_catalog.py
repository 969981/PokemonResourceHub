"""Build a local multi-game index of verified rendered segment outputs."""
import json
import sqlite3
import tempfile
from pathlib import Path
if __package__:
    from .audio_pcm_render import digest
else:
    from audio_pcm_render import digest


def collect(roots):
    sources=[]; segments=[]; seen=set()
    for root in roots:
        root=Path(root).resolve()
        summary=json.loads((root/"pipeline_summary.json").read_text(encoding="utf-8"))
        key=tuple(summary.get(k) for k in ("game","version","revision","audit_sha256","format","gain_db"))
        if not all(key[:4]) or key in seen:
            raise ValueError("missing or duplicate pipeline scope")
        seen.add(key)
        scope=len(sources)+1
        sources.append(dict(scope_id=scope,root=str(root),**summary))
        if not summary["static_candidates"]:
            continue
        manifest=json.loads((root/"music"/"manifest.json").read_text(encoding="utf-8"))
        if manifest["format"]!=summary["format"] or manifest["verified"]!=summary["verified"]:
            raise ValueError("pipeline manifest mismatch")
        rows=manifest["results"]
        if len(rows)!=manifest["count"] or len({r["segment_object_key"] for r in rows})!=len(rows):
            raise ValueError("invalid segment inventory")
        for row in rows:
            record=dict(scope_id=scope,**row)
            if row["status"]=="verified":
                name=row["output"]
                path=root/"music"/name
                if Path(name).name!=name or path.is_symlink() or digest(path)!=row["output_sha256"]:
                    raise ValueError("indexed output hash mismatch")
                record["local_path"]=str(path)
            segments.append(record)
    return dict(schema_version=1,sources=sources,segments=segments,
                verified=sum(r["status"]=="verified" for r in segments),
                original_playback_verified=False,publication_status="local_only")


def write_index(doc,path):
    path=Path(path).resolve()
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as td:
        tmp=Path(td)/"catalog.sqlite"
        db=sqlite3.connect(tmp)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript("""
            CREATE TABLE source_scope(scope_id INTEGER PRIMARY KEY,game TEXT NOT NULL,
                version TEXT NOT NULL,revision TEXT NOT NULL,record_json TEXT NOT NULL);
            CREATE TABLE segment(scope_id INTEGER NOT NULL REFERENCES source_scope,
                object_key INTEGER NOT NULL,status TEXT NOT NULL,pcm_sha256 TEXT,
                output_sha256 TEXT,record_json TEXT NOT NULL,PRIMARY KEY(scope_id,object_key));
            CREATE INDEX ix_segment_pcm ON segment(pcm_sha256);
            """)
            db.executemany("INSERT INTO source_scope VALUES (?,?,?,?,?)",
                           [(r["scope_id"],r["game"],r["version"],r["revision"],json.dumps(r,allow_nan=False)) for r in doc["sources"]])
            db.executemany("INSERT INTO segment VALUES (?,?,?,?,?,?)",
                           [(r["scope_id"],r["segment_object_key"],r["status"],r.get("pcm",{}).get("pcm_s16le_sha256"),
                             r.get("output_sha256"),json.dumps(r,allow_nan=False)) for r in doc["segments"]])
            if db.execute("PRAGMA foreign_key_check").fetchall() or db.execute("PRAGMA integrity_check").fetchone()!=("ok",):
                raise ValueError("database validation failed")
            db.commit()
        finally:
            db.close()
        import os
        os.link(tmp,path)


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("roots",nargs="+",type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    try:
        r=collect(a.roots)
        write_index(r,a.out)
    except (ValueError,KeyError,OSError,sqlite3.Error) as exc:
        p.error(str(exc))
    print(json.dumps(dict(scopes=len(r["sources"]),segments=len(r["segments"]),verified=r["verified"])))

if __name__=="__main__":
    main()
