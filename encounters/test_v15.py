import unittest
from lgpe_location_audit import candidates, audit, normalize

class TestLocation(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(normalize("Seafoam Isl (B3F) After"),"Seafoam Islands")
        self.assertEqual(normalize("Pokémon Tower"),"Pokemon Tower")
    def test_candidate_not_verified(self):
        rows=candidates([{"zone_id_hex":"0000000000000001","pkhex_location_id":None}],{1:{"description":"x/Route 1 (South)"}},["unused","Route 1"])
        self.assertEqual(rows[0]["pkhex_location_candidate"],1)
        self.assertIsNone(rows[0]["pkhex_location_id"])
    def test_ambiguous(self):
        with self.assertRaises(ValueError):
            candidates([{"zone_id_hex":"1"}],{1:{"description":"Route 1"}},["Route 1","Route 1"])
    def test_crossover(self):
        tables=[{"GroundTable":[{"Species":25,"Probability":1}],"WaterTable":[],"SkyTable":[]}]
        rows=[{"pkhex_location_candidate":28}]
        ref={"areas":[{"location":3,"to_area1":28,"to_area2":0,"slots":[{"species":25,"crossover_flags":1},{"species":16,"crossover_flags":0}]}]}
        r=audit(tables,rows,ref)
        self.assertEqual(r["direct"]["matched_pairs"],0)
        self.assertEqual(r["crossover_expanded"]["matched_pairs"],1)
        self.assertEqual(r["crossover_expanded"]["native_only_pairs"],0)
