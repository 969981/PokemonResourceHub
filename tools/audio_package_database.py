"""Write local package audit evidence as normalized SQLite metadata."""
import json
import sqlite3
import tempfile
from pathlib import Path
from contextlib import closing
if __package__:
    from .audio_music_composition import write_composition
else:
    from audio_music_composition import write_composition


def write_audit(report, out):
    target = out/"multi_package_bgm_audit.sqlite"
    with tempfile.NamedTemporaryFile(dir=out, suffix=".sqlite", delete=False) as f:
        tmp = Path(f.name)
    try:
        with closing(sqlite3.connect(tmp)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript("""
            CREATE TABLE audit_scope(game TEXT NOT NULL, version TEXT NOT NULL,
                repository TEXT NOT NULL, revision TEXT NOT NULL, bank_blob TEXT NOT NULL,
                schema_version INTEGER NOT NULL);
            CREATE TABLE package(name TEXT PRIMARY KEY NOT NULL, sha256 TEXT NOT NULL,
                record_json TEXT NOT NULL);
            CREATE TABLE declared_media(media_id TEXT PRIMARY KEY NOT NULL,
                status TEXT NOT NULL, selection_reason TEXT, record_json TEXT NOT NULL);
            CREATE TABLE nested_bank(id INTEGER PRIMARY KEY, package TEXT NOT NULL REFERENCES package(name),
                package_bank_id TEXT NOT NULL, language_id INTEGER NOT NULL, offset INTEGER NOT NULL,
                size INTEGER NOT NULL, bank_id TEXT, bank_version INTEGER, status TEXT NOT NULL,
                record_json TEXT NOT NULL, UNIQUE(package,package_bank_id,language_id));
            CREATE TABLE payload(sha256 TEXT PRIMARY KEY NOT NULL, size INTEGER NOT NULL);
            CREATE TABLE primary_candidate(media_id TEXT NOT NULL REFERENCES declared_media(media_id),
                ordinal INTEGER NOT NULL, sha256 TEXT NOT NULL REFERENCES payload(sha256),
                package TEXT REFERENCES package(name), origin TEXT NOT NULL,
                completeness TEXT NOT NULL, record_json TEXT NOT NULL, PRIMARY KEY(media_id,ordinal));
            CREATE TABLE nested_candidate(bank INTEGER NOT NULL REFERENCES nested_bank(id),
                media_id TEXT NOT NULL REFERENCES declared_media(media_id),
                sha256 TEXT NOT NULL REFERENCES payload(sha256), package_offset INTEGER NOT NULL,
                completeness TEXT NOT NULL, record_json TEXT NOT NULL, PRIMARY KEY(bank,media_id));
            CREATE INDEX ix_primary_hash ON primary_candidate(sha256);
            CREATE INDEX ix_nested_hash ON nested_candidate(sha256);
            """)
            def dump(r):
                return json.dumps(r,sort_keys=True)
            def payload(r):
                sha, size = r["media_sha256"], r["size"]
                db.execute("INSERT OR IGNORE INTO payload VALUES (?,?)",(sha,size))
                if db.execute("SELECT size FROM payload WHERE sha256=?",(sha,)).fetchone()[0] != size:
                    raise ValueError("hash size conflict")
                return sha
            db.execute("INSERT INTO audit_scope VALUES (?,?,?,?,?,?)",
                       tuple(report[k] for k in ("game","version","repository","revision","bank_blob","schema_version")))
            for p in report["packages"]:
                db.execute("INSERT INTO package VALUES (?,?,?)",(p["package"],p["package_sha256"],dump(p)))
            for r in report["entries"]:
                mid = r["media_id"]
                db.execute("INSERT INTO declared_media VALUES (?,?,?,?)",
                           (mid,r["status"],r.get("selection_reason"),dump(r)))
                for i,c in enumerate(r["payload_evidence"]):
                    db.execute("INSERT INTO primary_candidate VALUES (?,?,?,?,?,?,?)",
                               (mid,i,payload(c),c.get("package"),c["origin"],c["completeness"],dump(c)))
            for b in report["nested_bank_inventory"]["banks"]:
                cur = db.execute("""INSERT INTO nested_bank(package,package_bank_id,language_id,offset,size,
                    bank_id,bank_version,status,record_json) VALUES (?,?,?,?,?,?,?,?,?)""",
                    (b["package"],b["package_bank_id"],b["language_id"],b["offset"],b["size"],
                     b.get("bank_id"),b.get("bank_version"),b["status"],dump({k:v for k,v in b.items() if k!="media"})))
                for m in b["media"]:
                    db.execute("INSERT INTO nested_candidate VALUES (?,?,?,?,?,?)",
                               (cur.lastrowid,m["media_id"],payload(m),m["package_offset"],m["completeness"],dump(m)))
            graph = report.get("music_event_graph")
            if graph is not None:
                db.executescript("""
                CREATE TABLE event_bank(bank_key INTEGER PRIMARY KEY, bank_id INTEGER NOT NULL,
                    origin TEXT NOT NULL, record_json TEXT NOT NULL);
                CREATE TABLE event_object(object_key INTEGER PRIMARY KEY,
                    bank_key INTEGER NOT NULL REFERENCES event_bank, object_id INTEGER NOT NULL,
                    object_type INTEGER NOT NULL, record_json TEXT NOT NULL);
                CREATE TABLE event_edge(edge_key INTEGER PRIMARY KEY,
                    bank_key INTEGER NOT NULL REFERENCES event_bank,
                    source_object_key INTEGER REFERENCES event_object,
                    target_object_key INTEGER REFERENCES event_object,
                    resolution TEXT NOT NULL, record_json TEXT NOT NULL);
                CREATE TABLE event_reachability(event_object_key INTEGER NOT NULL REFERENCES event_object,
                    source_bank_key INTEGER NOT NULL REFERENCES event_bank, media_id TEXT NOT NULL,
                    record_json TEXT NOT NULL, PRIMARY KEY(event_object_key,source_bank_key,media_id));
                CREATE TABLE event_name(event_object_key INTEGER NOT NULL REFERENCES event_object,
                    name TEXT NOT NULL, source_blob TEXT NOT NULL, byte_offset INTEGER NOT NULL,
                    record_json TEXT NOT NULL, PRIMARY KEY(event_object_key,name,source_blob,byte_offset));
                CREATE INDEX ix_event_native ON event_object(bank_key,object_id);
                CREATE INDEX ix_event_edges_source ON event_edge(source_object_key);
                """)
                for r in graph["banks"]:
                    db.execute("INSERT INTO event_bank VALUES (?,?,?,?)",
                               (r["bank_key"],r["bank_id"],r["origin"],dump(r)))
                for r in graph["objects"]:
                    db.execute("INSERT INTO event_object VALUES (?,?,?,?,?)",
                               (r["object_key"],r["bank_key"],r["object_id"],r["object_type"],dump(r)))
                for r in graph["edges"]:
                    db.execute("INSERT INTO event_edge VALUES (?,?,?,?,?,?)",
                               (r["edge_key"],r["bank_key"],r["source_object_key"],r["target_object_key"],r["resolution"],dump(r)))
                for r in graph["reachability"]:
                    db.execute("INSERT INTO event_reachability VALUES (?,?,?,?)",
                               (r["event_object_key"],r["source_bank_key"],r["media_id"],dump(r)))
                for r in graph["event_names"]:
                    db.execute("INSERT INTO event_name VALUES (?,?,?,?,?)",
                               (r["event_object_key"],r["name"],r["source_blob"],r["byte_offset"],dump(r)))
            if report.get("music_composition") is not None:
                write_composition(db,report["music_composition"])
            if db.execute("PRAGMA foreign_key_check").fetchall():
                raise ValueError("foreign key failure")
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("SQLite integrity failure")
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
