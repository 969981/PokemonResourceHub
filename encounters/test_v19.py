import struct
import unittest
from lgpe_form_audit import correlate_forms

def personal():
    p=bytearray(160*84)
    p[25*84+0x20]=3
    struct.pack_into("<H",p,25*84+0x1c,152)
    struct.pack_into("<H",p,25*84+0x48,25)
    for i,g in ((25,127),(152,0),(153,255)):
        p[i*84+0x12]=g
        struct.pack_into("<H",p,i*84+0x48,25)
    return p

def row(i,s,f,m):
    return {"index":i,"field0":s,"field1":f,"field2":m}

class TestForm(unittest.TestCase):
    def test_base_and_two_forms(self):
        r=correlate_forms([row(0,25,0,3),row(1,25,0,12),row(2,25,1,3),row(3,25,2,48)],personal())
        self.assertEqual(r["gen1_matches"],3)
        self.assertEqual(r["gen1_nonbase_matches"],2)
        self.assertEqual([x["personal_index"] for x in r["rows"]],[25,152,153])
    def test_no_fallback_for_invalid_form(self):
        r=correlate_forms([row(0,25,3,15)],personal())
        self.assertIsNone(r["rows"][0]["personal_index"])
        self.assertEqual(r["gen1_matches"],0)
    def test_unassigned_sentinel(self):
        r=correlate_forms([row(0,65535,0,15)],personal())
        self.assertEqual(r["other_pairs"],1)
        self.assertIsNone(r["rows"][0]["personal_index"])
    def test_go_species_not_assumed(self):
        p=personal()
        struct.pack_into("<H",p,152*84+0x48,386)
        r=correlate_forms([row(0,25,1,3)],p)
        self.assertTrue(r["rows"][0]["gender_class_matches"])
        self.assertEqual(r["gen1_matches"],0)
