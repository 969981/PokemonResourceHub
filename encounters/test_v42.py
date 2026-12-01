import unittest
import bdsp_pkl
from bdsp_field_fixed_policy import native_unown_policy
from bdsp_release_gate import gate,fingerprint

class TestBDSPReleaseGate(unittest.TestCase):
    def test_zui_native_order(self):
        d={"table":[dict(zoneID=i,ground_mons=[dict(monsNo=201)]) for i in reversed(range(225,243))],
           "zui":[dict(zoneID=0,form=[int(j==i) for j in range(28)]) for i in range(18)]}
        p=native_unown_policy(d)
        self.assertEqual(p[225],(0,))
        self.assertEqual(p[242],(17,))
        d["zui"][0]["zoneID"]=225
        with self.assertRaises(ValueError):
            native_unown_policy(d)
    def test_strict_missing(self):
        with self.assertRaises(ValueError):
            gate({})
    def test_fingerprint_empty_area(self):
        raw=bdsp_pkl.encode(dict(schema=bdsp_pkl.SCHEMA,areas=[dict(location=24,slot_type=1,reserved=0,slots=[])]))
        self.assertEqual(fingerprint(raw)[:3],(1,0,len(raw)))
