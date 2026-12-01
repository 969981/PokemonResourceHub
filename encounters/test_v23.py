import struct
import tempfile
import unittest
from pathlib import Path
from encounter_database import connect,insert,source,j,export_and_verify
from generated_pkl_adapter import decode,generated,verify_pla,module

class TestGenerated(unittest.TestCase):
    def test_sv_fixed(self):
        raw=struct.pack("<HBBBBBBHHHHBBBB",25,0,5,0,1,0,1,1,2,3,4,5,0,0,0)
        r=decode("SV","fixed",raw)
        self.assertEqual(r[0][2:6],(25,0,5,5))
        self.assertEqual(r[0][-1]["location0"],5)
    def test_pla_locations_and_proof(self):
        m=module("test_pla","upstream/PLA/scripts/pla_encounter_pkl.py")
        raw=m.encode_pkl([{"locations":[3,5],"type":0,"slots":[dict(species=25,form=0,alpha=1,level_min=5,level_max=6,gender=0,flawless_ivs=3)]}])
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            db=connect(root/"db.sqlite")
            try:
                r=generated(db,"PLA","wild","encounter_la.pkl",raw,{"receipt_sha256":"synthetic"},"synthetic_only",source,insert,j)
                self.assertEqual(r[0][-1]["locations"],[3,5])
                self.assertEqual(db.execute("SELECT layer FROM source").fetchone()[0],"native_generated")
                self.assertEqual(export_and_verify(db,root)["generation_evidence"],1)
            finally:
                db.close()
    def test_bad_pla_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/"native-export-evidence.json").write_text('{"status":"FAILED"}')
            with self.assertRaises(ValueError):
                verify_pla(root,root,{},None)
    def test_truncated(self):
        for game,kind in (("PLA","wild"),("SV","fixed")):
            with self.assertRaises(ValueError):
                decode(game,kind,b"x")
