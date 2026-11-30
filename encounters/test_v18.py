import unittest
from lgpe_appearance_audit import correlate,parse_appearance
from lgpe_sky_signature import groups,FIELDS

class TestAppearance(unittest.TestCase):
    def test_union(self):
        personal=bytearray(152*84)
        personal[1*84+0x12]=127
        personal[2*84+0x12]=255
        rows=[{"field0":1,"field1":0,"field2":3},{"field0":1,"field1":0,"field2":12},{"field0":2,"field1":0,"field2":48},{"field0":2,"field1":1,"field2":15}]
        r=correlate(rows,personal)
        self.assertEqual(r["matched"],2)
        self.assertEqual(r["rows"][0]["observed_mask_union"],15)
        self.assertEqual(r["rows"][1]["observed_mask_union"],48)
    def test_truncated(self):
        with self.assertRaises(ValueError):
            correlate([],b"")
        with self.assertRaises(ValueError):
            parse_appearance(b"")

class TestSky(unittest.TestCase):
    def test_identical_signature_different_reference(self):
        t={f:0 for f in FIELDS}
        t.update(ZoneID=1,SkyTable=[{"Probability":100,"Species":16,"Form":0}])
        r=groups([t,{**t,"ZoneID":2}],[{"pkhex_location_candidate":3},{"pkhex_location_candidate":7}],{"areas":[{"location":3,"slots":[{"species":s} for s in (6,144,145,146,149)]}]})
        self.assertEqual(len(r),1)
        self.assertEqual(r[0]["native_zone_count"],2)
        self.assertEqual(r[0]["reference_missing_any_locations"],[7])
    def test_identity(self):
        with self.assertRaises(ValueError):
            groups([{"ZoneID":1}],[{"zone_id_hex":"2","pkhex_location_candidate":3}],{"areas":[]})
