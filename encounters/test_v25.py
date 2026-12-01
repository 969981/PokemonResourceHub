import tempfile
from pathlib import Path
import unittest
from encounter_database import connect,insert,source,j
from generated_pkl_adapter import decode,module,generated
from za_reference_coverage import coverage

class TestZAReference(unittest.TestCase):
    def test_reference_codec(self):
        m=module("test_za","upstream/ZA/scripts/encounters/za_pkl_codec.py")
        r=dict(Species=25,Form=0,Gender=255,LevelMin=5,LevelMax=7,IsAlpha=True,Shiny="Never")
        raw=m.write_pkl([{"Location":273,"Slots":[r,r]}])
        rows=decode("ZA","hyperspace",raw)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0][-1]["location_id"],273)
        self.assertEqual(rows[0][-1]["shiny_raw"],1)
        self.assertEqual(rows[1][1],1)
    def test_invalid_reference(self):
        with self.assertRaises(ValueError):
            decode("ZA","wild",b"x")
    def test_coverage(self):
        r=coverage([(1,0),(2,0),(3,1)],[(1,0),(1,0)],[(1,0),(2,0),(4,0)])
        self.assertEqual(r["matched"],2)
        self.assertEqual(r["both"],1)
        self.assertEqual(r["derived_only"],[(3,1)])
        self.assertEqual(r["reference_only"],[(4,0)])
    def test_reference_index_excludes_generated(self):
        m=module("test_za","upstream/ZA/scripts/encounters/za_pkl_codec.py")
        raw=m.write_pkl([{"Location":273,"Slots":[dict(Species=25,Form=0,Gender=255,LevelMin=5,LevelMax=5,IsAlpha=False,Shiny="Random")]}])
        with tempfile.TemporaryDirectory() as td:
            db=connect(Path(td)/"db.sqlite")
            try:
                generated(db,"ZA","hyperspace","synthetic.pkl",raw,{"receipt_sha256":"synthetic"},"synthetic_only",source,insert,j)
                self.assertEqual(db.execute("SELECT count(*) FROM reference_encounter_index").fetchone()[0],0)
            finally:
                db.close()
