import json
import sqlite3
import unittest
from bdsp_field_database import SCHEMA,MONS_FIELDS,compare,stable_unique

class TestBDSPFieldDatabase(unittest.TestCase):
    def test_stable(self):
        self.assertEqual(stable_unique([(1,2,3),(2,2,3),(1,2,3)]),[(1,2,3),(2,2,3)])
    def test_compare(self):
        with sqlite3.connect(":memory:") as db:
            db.executescript(SCHEMA)
            r={f:[] for f in MONS_FIELDS}
            r["water_mons"]=[dict(monsNo=72,minlv=10,maxlv=20),dict(monsNo=0,minlv=0,maxlv=0)]
            db.execute("INSERT INTO field_region VALUES (?,?,?,?)",("bd",0,24,json.dumps(r)))
            ref={"areas":[dict(location=24,slot_type=2,slots=[dict(species=72,form=0,level_min=10,level_max=20)]),
                          dict(location=25,slot_type=8,slots=[])]}
            d=compare(db,"bd",ref)
            self.assertEqual(d["by_type"][2]["exact_collapsed_set"],1)
            self.assertEqual(d["by_type"][8]["no_native_zone"],1)
            self.assertFalse(d["legality_proven"])
