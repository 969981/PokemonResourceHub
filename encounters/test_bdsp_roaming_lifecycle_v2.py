import unittest
from fractions import Fraction
from bdsp_roaming_lifecycle_v2 import RoamingSnapshot,battle_boundary
from bdsp_roaming_movement_reference import ZoneRow
from bdsp_roaming_raw_save_inspection import inspect_bytes
from test_bdsp_roaming_raw_save_inspection import fixture,REFERENCE
import json
import struct

class LifecycleV2Tests(unittest.TestCase):
    def setUp(self):
        self.report=inspect_bytes(fixture(),json.loads(REFERENCE.read_text()))
        self.rows=[ZoneRow(10,(20,)),ZoneRow(20,(10,))]
    def snapshot(self,zone=0,state=1):
        r=self.report["records"][0].copy();fields=r["fields"].copy()
        raw=bytearray.fromhex(r["raw_hex"]);struct.pack_into("<i",raw,0,zone);raw[28]=state
        fields["ZoneIDIndex"]=zone;fields["EncountStatus"]=state
        r.update(fields=fields,raw_hex=raw.hex())
        return RoamingSnapshot.from_report(r)
    def test_movement(self):
        s=self.snapshot()
        self.assertEqual(s.describe(self.rows)["zone_id"],10)
        self.assertEqual(s.movement(self.rows,branch_roll=1,neighbor_index=0)["to_zone_id"],20)
        self.assertEqual(s.values()["ZoneIDIndex"],0)
        self.assertEqual(sum(map(Fraction,s.conditional_distribution(self.rows)["probabilities"])),1)
    def test_inactive_unknown(self):
        for state in (0,2,3):
            s=self.snapshot(-1,state);self.assertFalse(s.movement(self.rows)["changed"])
            self.assertIsNone(s.describe(self.rows)["zone_id"])
            with self.assertRaises(ValueError):s.conditional_distribution(self.rows)
        s=self.snapshot(0,255);self.assertIsNone(s.describe(self.rows)["status_name"])
        with self.assertRaises(ValueError):s.event("league")
    def test_event_and_battle(self):
        s=self.snapshot(state=2)
        self.assertEqual(s.event("league")["status"],1)
        self.assertEqual(s.values()["EncountStatus"],2)
        self.assertTrue(battle_boundary(5)["capture_entry_guard"])
        self.assertTrue(battle_boundary(1)["persistence_skip_guard"])
        self.assertFalse(battle_boundary(5)["state_write_verified"])
    def test_mismatched_report(self):
        r=self.report["records"][0].copy();r["fields"]=r["fields"]|{"Hp":9999}
        with self.assertRaises(ValueError):RoamingSnapshot.from_report(r)
    def test_explicit_seed(self):
        s=self.snapshot()
        with self.assertRaises(TypeError):s.generator()
        with self.assertRaises(ValueError):s.generator(ec_seed=1<<32)
        self.assertFalse(s.generator(ec_seed=1)["stored_seed_to_ec_verified"])
if __name__=="__main__":unittest.main()
