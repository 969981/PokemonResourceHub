import struct
import unittest
from swsh_database_adapter import decode_swsh,codec

class TestSwshDatabase(unittest.TestCase):
    def test_wild_duplicate_group(self):
        group=dict(weather_mask=1,level_min=5,level_max=7,slot_type=0,slots=[dict(species=25,form=0)])
        doc=dict(kind="wild",signature="sw",areas=[dict(area_index=0,location_id=3,groups=[group,group])])
        rows=decode_swsh("wild_symbol",codec.encode(doc))
        self.assertEqual(len(rows),2)
        self.assertEqual([r[-1]["group_index"] for r in rows],[0,1])
    def test_nest_levels_are_derived(self):
        raw=struct.pack("<H8B",25,0,255,4,0,1,0,4,3)
        r=decode_swsh("nest",raw)[0]
        self.assertEqual(r[4:6],(15,60))
        self.assertEqual(r[-1]["level_evidence"],"rank_derived_bounds")
    def test_max_lair(self):
        raw=struct.pack("<HBB4HBB",25,0,65,1,2,3,4,1,0)
        self.assertEqual(decode_swsh("max_lair",raw)[0][4:6],(65,65))
    def test_bad_stride(self):
        with self.assertRaises(ValueError):
            decode_swsh("dist",b"x")
