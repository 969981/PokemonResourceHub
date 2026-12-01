import unittest
from early_pkl_adapter import decode,encode,rows

class TestEarly(unittest.TestCase):
    def test_gen2_rates_and_unown(self):
        area=dict(header=dict(location_id=1,second_raw=2,slot_type=2,area_rate=30),slots=[dict(species=201,form=31,slot_number=0,level_min=5,level_max=5,slot_rate=40)],padding=3)
        raw=encode([area],2,"g2")
        r=rows(raw,2,"g2")[0]
        self.assertEqual(r[2:4],(201,31))
        self.assertEqual(r[-1]["slot_rate"],40)
        self.assertEqual(r[-1]["area_padding"],3)
    def test_gen3_swarm_moves(self):
        a=dict(header=dict(location_id=2,second_raw=0,slot_type=6,area_rate=1),slots=[dict(species=25,form=0,slot_number=0,level_min=5,level_max=5,moves=[1,2,3,4])],padding=2)
        raw=encode([a],3,"rs",True)
        self.assertEqual(rows(raw,3,"rs",True)[0][-1]["moves"],[1,2,3,4])
    def test_gen5_placeholder(self):
        a=dict(header=dict(location_id=2,slot_type=1,reserved=0),slots=[dict(species=0,form=0,reserved_bit10=0,level_min=0,level_max=0)],padding=0)
        raw=encode([a],5,"51")
        self.assertEqual(rows(raw,5,"51")[0][-1]["record_status"],"species_zero_placeholder")
    def test_truncated(self):
        with self.assertRaises(ValueError):
            decode(b"g1",1,"g1")
