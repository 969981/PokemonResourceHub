import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from resourcehub.database.unified import create_schema, safe_path
from resourcehub.resolver import ResourceResolver

class UnifiedTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.db=self.root/"catalog.sqlite"
        with closing(sqlite3.connect(self.db)) as c,c:
            create_schema(c)
            c.execute("INSERT INTO catalog_source VALUES ('PKHEX','v','sha','PKHEX/v')")
            c.execute("INSERT INTO content_asset VALUES (?,?,?,?)",("a"*64,1,1,1))
            for i,(key,status,mapping) in enumerate([("b_25","indexed","verified"),("a_6","indexed","verified"),("b_unknown","indexed","verified"),("bad","quarantined_dimension","verified"),("candidate","indexed","inferred")],1):
                path=f"PKHEX/v/{key}.png"
                p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b"x")
                c.execute("INSERT INTO asset_file VALUES (?,?,?,?,?,?,?,?)",(i,"PKHEX",path,key+".png","a"*64,"pokemon","box_icon",status))
                c.execute("INSERT INTO resource_lookup VALUES (?,?,?,?,?,?,?,?,?,?)",(i,"PKHEX","ResX:PKHeX.Drawing.PokeSprite","resource_key",key,"",i,mapping,"fixture","{}"))
        self.r=ResourceResolver(self.db,self.root)
    def test_exact(self):
        self.assertEqual(self.r.pokemon(25)["resolved_key"],"b_25")
        self.assertIsNone(self.r.pokemon(25,shiny=True))
        self.assertEqual(self.r.pokemon(25,shiny=True,fallback=True)["match_status"],"normal_fallback")
    def test_unknown_and_quarantine(self):
        self.assertEqual(self.r.pokemon(99,fallback=True)["match_status"],"unknown_placeholder")
        self.assertIsNone(self.r.pkhex_key("bad"))
        self.assertIsNone(self.r.pkhex_key("candidate"))
        self.assertEqual(self.r.resolve("PKHEX","ResX:PKHeX.Drawing.PokeSprite","resource_key","candidate",allow_candidate=True)["match_status"],"inferred")
    def test_path_safety(self):
        for path in ("../a.png","/a.png","a\\b.png","C:/x.png"):
            with self.assertRaises(ValueError):safe_path(self.root,path)
