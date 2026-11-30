import struct
import unittest
from tools.audio_gain_parameters import bus_index

def fixture(version,root=False):
    prefix=struct.pack("<I",0 if root else 10)
    if root:
        prefix+=struct.pack("<I",50)
    prefix+=struct.pack("<BBf",1,5,-6.)
    prefix+=struct.pack("<BB",0,0)
    if version>=135:
        prefix+=struct.pack("<I",0)
    prefix+=struct.pack("<BHIB",0,32,2,0)
    prefix+=struct.pack("<ifI",100,-12.,1)
    prefix+=struct.pack("<IfiiBB",20,-6.,250,500,4,5)
    prefix+=struct.pack("<BB BIBB",1,0,0,123,1,0)
    prefix+=struct.pack("<IBB",456,1,0)
    if version>=137:
        prefix+=struct.pack("<BBIB",1,0,789,1)
    # RTPC count, state property count, state group count.
    prefix+=struct.pack("<HBB",0,0,0)
    return prefix

class FullBusTests(unittest.TestCase):
    def test_exact_end_versions(self):
        for version in (128,135,145):
            for root in (False,True):
                r=bus_index(fixture(version,root),version)
                self.assertEqual(r["full_status"],"standard_subset_exact_end")
                self.assertEqual(r["ducking"][0]["fade_out_ms"],250)
                self.assertEqual(r["ducking"][0]["fade_in_ms"],500)
                self.assertEqual(r["effects"][0]["fx_id"],123)
                self.assertEqual(r["bus_settings"]["channel_count"],2)
                self.assertEqual(r["rtpc_curves"],[])
                self.assertEqual(r["state_groups"],[])
                if version>=137:
                    self.assertEqual(r["metadata"][0]["fx_id"],789)

    def test_all_truncated_and_extra(self):
        raw=fixture(145,True)
        for i in range(len(raw)):
            self.assertNotEqual(bus_index(raw[:i],145).get("full_status"),"standard_subset_exact_end")
        self.assertEqual(bus_index(raw+b"x",145)["full_status"],"unresolved")

    def test_3d_stops_without_losing_properties(self):
        raw=bytearray(fixture(145))
        raw[10]=3
        r=bus_index(raw,145)
        self.assertEqual(r["full_status"],"unresolved")
        self.assertEqual(r["properties"][0]["float_value_candidate"],-6.)
        self.assertIn("3D",r["error"])
