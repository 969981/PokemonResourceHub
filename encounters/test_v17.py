import unittest
from lgpe_special_spawn_audit import profile, MEDIA

def table():
    t={"ZoneID":1,"TrainerRankMin":0,"TrainerRankMax":0,"SkySpawnAllowed":True,"SkySpawnCountMax":3,"SkySpawnDuration":150,"SkyTableEncounterRate":2,"SkyTableRandChanceTotal":100}
    for m in MEDIA:
        t.update({m+"Table":[],m+"TableLevelMin":3,m+"TableLevelMax":56})
    t["SkyTable"]=[{"Species":16,"Form":0,"Probability":1}]
    t["OldRodTable"]=[{"Species":113,"Form":0,"Probability":0}]
    return t

def ref():
    return {"areas":[{"location":3,"to_area1":28,"to_area2":0,"slots":[
        {"species":s,"crossover_flags":int(s in (6,149)),"level_min":3,"level_max":56}
        for s in (6,144,145,146,149)]}]}

class TestSpecial(unittest.TestCase):
    def test_profiles(self):
        d=profile([table()],[{"zone_id_hex":"1","pkhex_location_candidate":3}],ref())
        self.assertEqual(d["species"][6]["reference_expanded_locations"],[3,28])
        self.assertEqual(d["species"][144]["reference_expanded_locations"],[3])
        self.assertTrue(d["reference_charizard_dragonite_identical"])
        self.assertTrue(d["reference_three_birds_identical"])
        self.assertEqual(d["native_positive_sky_zone_rows"],1)
    def test_zero_and_rod_preserved(self):
        d=profile([table()],[{"pkhex_location_candidate":3}],ref())
        self.assertEqual(d["species"][113]["native_records"][0]["medium"],"OldRod")
        self.assertEqual(d["species"][113]["native_positive_locations"],[])
    def test_identity(self):
        with self.assertRaises(ValueError):
            profile([table()],[{"zone_id_hex":"2","pkhex_location_candidate":3}],ref())
    def test_difference(self):
        r=ref()
        r["areas"][0]["slots"][0]["level_max"]=55
        self.assertFalse(profile([table()],[{"pkhex_location_candidate":3}],r)["reference_charizard_dragonite_identical"])
