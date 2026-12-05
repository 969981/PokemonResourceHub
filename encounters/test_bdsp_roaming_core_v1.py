import unittest
from bdsp_roaming_core_v1 import RoamingInput,reconstruct,capture_reference
from bdsp_native_identity_replay import shiny_xor
from bdsp_native_rare_type_replay import rare_type

class RoamingCoreTests(unittest.TestCase):
    def test_seed_zero_original(self):
        a=reconstruct(RoamingInput(481,0,0))
        self.assertEqual(a["prefix"]["tid"],1352222372)
        self.assertEqual(a["prefix"]["pid"],3624271020)
        self.assertEqual(a["prefix"]["iv"],[31,3,0,31,29,31])
        self.assertEqual((a["sex"],a["tail"]["friendship"],a["tail"]["height"],a["tail"]["weight"]),(2,140,188,84))
        b=reconstruct(RoamingInput(481,0))
        self.assertEqual((b["tail"]["nature"],b["tail"]["height"],b["tail"]["weight"]),(24,118,82))
        self.assertEqual(a["prefix"],b["prefix"])
    def test_capture_reference(self):
        for species in (481,488):
            for seed in (0,1,0x7fffffff,0xffffffff):
                for tid in (0,0x12345678,0xffffffff):
                    r=capture_reference(RoamingInput(species,seed),tid)
                    self.assertEqual(rare_type(shiny_xor(r["prefix"]["tid"],r["prefix"]["pid"])),r["rare_type"])
                    self.assertEqual(r["pkhex_seed_excluded"],seed==0x7fffffff)
                    self.assertFalse(r["pb8_legality_verified"])
    def test_bounds(self):
        for args in ((25,0),(481,-1),(488,0x100000000),(481,0,25)):
            with self.assertRaises(ValueError):RoamingInput(*args)
if __name__=="__main__":unittest.main()
