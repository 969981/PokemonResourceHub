import unittest
from bdsp_roaming_caller_traits import ANCHORS,select_traits,verify_anchors

class RoamingCallerTraitsTests(unittest.TestCase):
    def test_sync_domain(self):
        for nature in range(26):
            self.assertEqual(select_traits(28,sex=1,nature=nature),
                (255,nature if nature!=25 else 65535))
    def test_cute_charm_domain(self):
        for sex in range(256):
            self.assertEqual(select_traits(56,sex=sex,nature=0),
                (sex if sex<2 else 255,65535))
    def test_default_and_width(self):
        for ability in (0,1,27,29,55,57,255):
            self.assertEqual(select_traits(ability,sex=1,nature=12),(255,65535))
        with self.assertRaises(ValueError):select_traits(56,sex=256)
        with self.assertRaises(ValueError):select_traits(28,nature=-1)
    def test_anchor_drift(self):
        report=dict(windows=[dict(rva=entry,operands=[
            dict(site=site,operation=op,operands=args) for site,(op,args) in anchors.items()])
            for entry,anchors in ANCHORS.items()])
        self.assertEqual(verify_anchors(report)["matched"],25)
        report["windows"][0]["operands"][0]["operands"]="w8, #0"
        with self.assertRaises(ValueError):verify_anchors(report)

if __name__=="__main__":unittest.main()
