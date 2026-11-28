"""SQLite bootstrap; production importers are not implemented yet."""
import sqlite3
from contextlib import closing
from pathlib import Path
from resourcehub.catalog import ROOT

def init_db(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1):
            raise ValueError(f"unsupported database version {version}")
        if version == 0:
            if db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchone():
                raise ValueError("refusing to initialize nonempty unversioned database")
            db.executescript((ROOT / "schemas/database/001_initial.sql").read_text(encoding="utf-8"))
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("database integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("database foreign key check failed")
    return path
