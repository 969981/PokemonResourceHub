import struct
import unittest
from bdsp_underground_native import Reader, row, decode_target, FIELDS

class TestUndergroundNative(unittest.TestCase):
    def test_region(self):
        self.assertEqual(row(Reader(struct.pack("<iii",25,3,6)),"region"),dict(monsno=25,version=3,zukanflag=6))
    def test_positions(self):
        r=Reader(struct.pack("<ii3f",543,1,1.5,2.5,3.5))
        self.assertEqual(row(r,"position"),dict(ZoneID=543,Locator=[[1.5,2.5,3.5]]))
    def test_object_and_tail(self):
        name=b"UgEncount_02"
        data=b"\0"*28+struct.pack("<i",len(name))+name+struct.pack("<iiii",1,25,3,6)
        tree=[dict(level=4,name=k) for k in FIELDS["region"]]
        path="assets/ugassets/datatable/ug_encounttable/ugencount_02.asset"
        self.assertEqual(decode_target(Reader(data),tree,path)["rows"][0]["monsno"],25)
        with self.assertRaises(ValueError):
            decode_target(Reader(data+b"x"),tree,path)
        with self.assertRaises(ValueError):
            decode_target(Reader(data),[],path)
    def test_count(self):
        with self.assertRaises(ValueError):
            Reader(struct.pack("<i",-1)).count()
