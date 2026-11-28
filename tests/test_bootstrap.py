import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from resourcehub.catalog import load_catalog, validate_catalog
from resourcehub.database import init_db

class BootstrapTests(unittest.TestCase):
    def test_catalog(self):
        catalog = load_catalog()
        self.assertGreaterEqual(validate_catalog(catalog), 20)
        ids = {g["id"] for g in catalog["games"]}
        self.assertTrue({"RGBY", "GSC", "RSE", "DPPt", "XY", "HOME", "PKHEX", "ZA"} <= ids)
    def test_duplicate_game(self):
        catalog = load_catalog()
        catalog["games"].append(catalog["games"][0])
        with self.assertRaises(ValueError):
            validate_catalog(catalog)
    def test_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.sqlite"
            init_db(p)
            init_db(p)
            with closing(sqlite3.connect(p)) as db, db:
                db.execute("PRAGMA foreign_keys=ON")
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT INTO game_release VALUES ('x','absent','a','b','c','d','')")
    def test_unversioned_database_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.sqlite"
            with closing(sqlite3.connect(p)) as db, db:
                db.execute("CREATE TABLE unrelated(id INTEGER)")
            with self.assertRaises(ValueError):
                init_db(p)

if __name__ == "__main__":
    unittest.main()
