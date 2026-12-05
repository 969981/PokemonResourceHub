import unittest
from lgpe_difference_audit import detail

def table():
    t={"ZoneID":1}
    for m in ("Ground","Water","Sky"):
        t.update({m+"Table":[],m+"TableLevelMin":3,m+"TableLevelMax":56,
                  m+"SpawnAllowed":True,m+"SpawnCountMax":3,m+"TableEncounterRate":2})
    t["SkyTable"]=[{"Species":16,"Form":0,"Probability":100},{"Species":17,"Form":0,"Probability":10}]
    return t

def ref():
    return {"areas":[{"location":4,"to_area1":30,"to_area2":0,"slots":[
        {"species":16,"crossover_flags":1,"level_min":3,"level_max":8},
        {"species":25,"crossover_flags":0,"level_min":3,"level_max":56}]}]}

class TestDifference(unittest.TestCase):
    def test_crossover_and_level(self):
        d=detail([table()],[{"zone_id_hex":"1","pkhex_location_candidate":30}],ref())
        self.assertEqual(d["direct"]["matched"],0)
        self.assertEqual(d["expanded"]["matched"],1)
        self.assertEqual(d["expanded"]["native_only"],1)
        self.assertEqual(d["missing_rows"][0]["species"],17)
        self.assertEqual(d["level_not_covered"][0]["species"],16)
        self.assertEqual(d["extra_pair_count_by_species"],{16:1,25:1})
    def test_gate(self):
        t=table()
        t["SkySpawnAllowed"]=False
        d=detail([t],[{"pkhex_location_candidate":30}],ref())
        self.assertEqual(d["basic_gate_expanded"]["native"],0)
        self.assertEqual(d["expanded"]["native"],2)
    def test_zone_identity(self):
        with self.assertRaises(ValueError):
            detail([table()],[{"zone_id_hex":"2","pkhex_location_candidate":30}],ref())
    def test_zero_probability(self):
        t=table()
        t["SkyTable"][1]["Probability"]=0
        d=detail([t],[{"pkhex_location_candidate":30}],ref())
        self.assertEqual(d["expanded"]["native_only"],0)
