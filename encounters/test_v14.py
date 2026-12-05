import unittest
import struct
import bdsp_pkl
from lgpe_zone_crosswalk import join

class TestBDSP(unittest.TestCase):
    def test_roundtrip_preserves_bit10(self):
        raw=b"bs"+struct.pack("<HIIHBBHBB",1,12,20,486,2,0,25|(1<<10)|(3<<11),5,10)
        d=bdsp_pkl.decode(raw)
        self.assertEqual(d["areas"][0]["slots"][0]["form"],3)
        self.assertEqual(d["areas"][0]["slots"][0]["reserved_bit10"],1)
        self.assertEqual(bdsp_pkl.encode(d),raw)
    def test_bad_magic(self):
        with self.assertRaises(ValueError):
            bdsp_pkl.decode(b"gg"+b"\0"*20)
    def test_bad_offset(self):
        with self.assertRaises(ValueError):
            bdsp_pkl.decode(b"bs"+struct.pack("<HII",1,12,11))
    def test_form_overflow(self):
        d={"schema":bdsp_pkl.SCHEMA,"areas":[{"location":1,"slot_type":1,"reserved":0,"slots":[{"species":25,"form":32,"reserved_bit10":0,"level_min":5,"level_max":10}]}]}
        with self.assertRaises(ValueError):
            bdsp_pkl.encode(d)

class TestZone(unittest.TestCase):
    def setUp(self):
        self.z={"entries":[{"hash":"fedcba9876543210","label":"synthetic","index":0}]}
        self.e={"tables":[{"ZoneID":0xfedcba9876543210}]}
    def test_exact_uint64(self):
        row=join(self.z,self.e)[0]
        self.assertEqual(row["zone_id_hex"],"fedcba9876543210")
        self.assertIsNone(row["pkhex_location_id"])
    def test_unknown(self):
        with self.assertRaises(ValueError):
            join(self.z,{"tables":[{"ZoneID":1}]})
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            join(self.z,{"tables":self.e["tables"]*2})
    def test_duplicate_hash(self):
        with self.assertRaises(ValueError):
            join({"entries":self.z["entries"]*2},self.e)
