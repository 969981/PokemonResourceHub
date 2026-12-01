import unittest
from bdsp_minimap_policy import make_policy

class TestBDSPMinimapPolicy(unittest.TestCase):
    def test_native_icon_policy(self):
        def t(kind,rows,name=""):
            return dict(kind=kind,rows=rows,name=name)
        native={"tables":[t("region",[dict(monsno=422,version=1)],"UgEncount_04"),
            t("randmark",[dict(id=4,FileName="UgEncount_04")]),
            t("pokemon",[dict(monsno=422,flagrate=[1]*6)]),
            t("position",[dict(ZoneID=591)]),
            t("level",[dict(MinLv=16,MaxLv=20)])]}
        mini={"MapGroup":[dict(ID=6,zoneid=[591])],
              "Icon":[dict(zoneid=591,mapGroupID=6,Default=8,Open=11,IsEast=1)]}
        policy=make_policy(native,mini)[-1]
        self.assertEqual(policy["room_min"],{591:2})
        self.assertEqual(policy["candidates"],{591:(4,)})
        self.assertEqual(policy["forms"],{(591,422):1})
        self.assertEqual(policy["species_min"],{(422,1):2})
        mini["Icon"][0]["mapGroupID"]=2
        with self.assertRaises(ValueError):
            make_policy(native,mini)
