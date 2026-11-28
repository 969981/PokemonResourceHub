import sqlite3
import unittest
from resourcehub.browser import search

class BrowserTests(unittest.TestCase):
    def test_search_bound_parameters(self):
        with sqlite3.connect(":memory:") as db:
            db.row_factory=sqlite3.Row
            db.executescript("CREATE TABLE asset_file(id INTEGER,source_id TEXT,source_path TEXT,category TEXT,usage TEXT,status TEXT,sha256 TEXT);CREATE TABLE resource_lookup(file_id INTEGER,business_key TEXT);INSERT INTO asset_file VALUES(1,'LA','foo.png','pokemon','archive_image','candidate','abcd');INSERT INTO resource_lookup VALUES(1,'25');")
            self.assertEqual(search(db,"LA","pokemon","25")["total"],1)
            self.assertEqual(search(db,q="' OR 1=1 --")["total"],0)
            self.assertEqual(search(db,q="FOO")["rows"][0]["id"],1)
