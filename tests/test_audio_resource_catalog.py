import sqlite3
import tempfile
import unittest
from collections import Counter
from contextlib import closing
from pathlib import Path
from tools.audio_resource_catalog import load_catalog, write_catalog, ROOT

class MusicCatalogTests(unittest.TestCase):
    def test_actual_metadata_and_sqlite(self):
        doc=load_catalog(ROOT/"catalog")
        self.assertEqual(len(doc["sources"]),8)
        self.assertEqual(Counter(m["classification"] for m in doc["media"]),
                         {"bgm_declared":135,"unclassified_audio":3241})
        self.assertTrue(all(m["payload_status"]=="not_converted" for m in doc["media"]))
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            write_catalog(doc,out)
            write_catalog(doc,out)
            with closing(sqlite3.connect(out/"music_resource_catalog.sqlite")) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM media").fetchone()[0],3376)
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
