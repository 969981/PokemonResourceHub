import struct
import unittest
from bdsp_underground_native import Reader
from bdsp_masterdata_inventory import decode_rows,FIELD_NAMES

class TestBDSPMasterdata(unittest.TestCase):
    def test_honey(self):
        tree=[dict(level=4,name=k) for k in FIELD_NAMES["HoneyTree"]]
        raw=struct.pack("<iiiffiiiii",1,359,493,7.0,17.0,1,1,2,3,4)
        d=decode_rows(Reader(raw),"HoneyTree",tree)
        self.assertEqual(d["HoneyTreeIndex"][0]["ZoneID"],359)
        self.assertEqual(d["HoneyTreeShake"][0]["Super"],4)
        with self.assertRaises(ValueError):
            decode_rows(Reader(raw+b"x"),"HoneyTree",tree)
    def test_jump(self):
        tree=[dict(level=4,name=k) for k in FIELD_NAMES["UgJumpPos"]]
        d=decode_rows(Reader(struct.pack("<iiiiff",1,453,3,508,49.0,34.0)),"UgJumpPos",tree)
        self.assertEqual(d["Data"][0]["ZoneID"],508)
    def test_warp(self):
        tree=[dict(level=4,name=k) for k in FIELD_NAMES["warp"]]
        raw=struct.pack("<i3fi2f6ii",1,3.0,0.0,18.75,0,1.0,1.5,508,1,1,4000,3,999,0)
        d=decode_rows(Reader(raw),"MapWarp_UGSPACE01",tree)
        self.assertEqual(d["Data"][0]["WarpZone"],508)
        self.assertEqual(d["Data"][0]["ConnectionName"],"")
