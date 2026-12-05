import tempfile
from pathlib import Path
import unittest
import sqlite3
from encounter_database import connect,insert,add_reference,add_native_wild,add_events,export_and_verify,MEDIA,j,csv_cell

class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.db=connect(self.root/"test.sqlite")
    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()
    def src(self,i,layer):
        return insert(self.db,"source",game="LGPE",edition="gp",layer=layer,repository="test",revision="r",path=str(i),git_blob="x",bytes=0,sha256="y")
    def test_reference_crossover_and_exports(self):
        s=self.src(1,"reference")
        add_reference(self.db,s,{"areas":[{"location":3,"reserved":0,"to_area1":28,"to_area2":0,"slots":[{"species":16,"crossover_flags":1,"level_min":3,"level_max":8}]}]},"LGPE","wild_reference")
        self.assertEqual([r[0] for r in self.db.execute("SELECT location FROM reference_location_slots ORDER BY location")],[3,28])
        self.assertEqual(export_and_verify(self.db,self.root)["slot"],1)
    def test_native_zero_probability_and_uint64(self):
        s=self.src(1,"native")
        evidence=[self.src(i,"mapping_evidence") for i in (2,3,4)]
        t={"ZoneID":0xfedcba9876543210}
        for m in MEDIA:
            t.update({m+"Table":[{"Species":0,"Form":0,"Probability":0}],m+"TableEncounterRate":0,m+"TableLevelMin":0,m+"TableLevelMax":0,m+"TableRandChanceTotal":0})
        m={"zone_id_hex":"fedcba9876543210","zone_label":"synthetic","area":"a","description":"x","pkhex_location_candidate":3}
        add_native_wild(self.db,s,{"tables":[t]},[m],evidence)
        self.assertEqual(self.db.execute("SELECT count(*) FROM slot WHERE probability=0").fetchone()[0],6)
        r=self.db.execute("SELECT native_zone_hex,reference_location FROM area").fetchone()
        self.assertEqual(tuple(r),("fedcba9876543210",None))
        self.assertIn("18364758544493064720",j(t))
        self.assertEqual(export_and_verify(self.db,self.root)["encounter_group"],6)
    def test_events(self):
        s=self.src(1,"native")
        add_events(self.db,s,{"entries":[{"index":0,"properties":{"Hash":2**64-1,"Species":25,"Form":0,"Level":5},"raw_hex":"00"}]},"gift")
        self.assertEqual(self.db.execute("SELECT event_hash_hex FROM event").fetchone()[0],"ffffffffffffffff")
        self.assertEqual(export_and_verify(self.db,self.root)["event"],1)
    def test_fk_and_null(self):
        with self.assertRaises(sqlite3.IntegrityError):
            insert(self.db,"area",source_id=123,source_index=0,mapping_status="test",raw_json="{}")
        self.assertNotEqual(csv_cell(None),csv_cell(r"\N"))
