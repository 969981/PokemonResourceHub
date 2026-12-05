import unittest
from bdsp_roaming_movement_reference import ZoneRow,resolve_zone_id,next_row,verify_movement,ANCHORS,CALLS

class RoamingMovementTests(unittest.TestCase):
    def setUp(self):
        self.rows=[ZoneRow(197,(201,)),ZoneRow(201,(197,354)),ZoneRow(354,(201,))]
    def test_row_index_not_zone_id(self):
        self.assertEqual(resolve_zone_id(self.rows,354),2)
        self.assertIsNone(resolve_zone_id(self.rows,999))
        self.assertEqual(resolve_zone_id(self.rows+[self.rows[0]],197),0)
    def test_neighbor(self):
        self.assertEqual(next_row(self.rows,1,1,branch_roll=5,neighbor_index=1),2)
        self.assertEqual(next_row(self.rows,1,1,branch_roll=1,neighbor_index=0),0)
        self.assertEqual(next_row([ZoneRow(197,(999,))],0,1,branch_roll=1,neighbor_index=0),0)
    def test_random_offset(self):
        self.assertEqual(next_row(self.rows,2,1,branch_roll=0,random_offset=2),1)
        self.assertEqual(next_row(self.rows,2,3),2)
        with self.assertRaises(ValueError):next_row(self.rows,2,1,branch_roll=0,random_offset=0)
    def test_evidence_gate(self):
        report=dict(windows=[dict(rva=rva,sha256=digest,
            operands=[dict(site=site,operation=op,operands=args) for site,(op,args) in anchors.items()],
            direct_calls=[dict(site=site,target=target) for site,target in CALLS.get(rva,{}).items()])
            for rva,(digest,anchors) in ANCHORS.items()])
        r=verify_movement(report)
        self.assertEqual(r["operand_matches"],28)
        self.assertEqual(r["call_matches"],5)
        report["windows"][0]["operands"][0]["operands"]="w8, [x8, #0x14]"
        with self.assertRaises(ValueError):verify_movement(report)
if __name__=="__main__":unittest.main()
