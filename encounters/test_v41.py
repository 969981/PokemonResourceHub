import unittest
from bdsp_field_fixed_policy import base_areas,additional,zui_audit,GROUND,UNOWN_COMMON
from bdsp_field_database import METHODS

class TestFixedFieldPolicy(unittest.TestCase):
    def test_unown_order(self):
        r=dict(zoneID=225,ground_mons=[dict(monsNo=201,minlv=19,maxlv=19),dict(monsNo=201,minlv=20,maxlv=20)])
        a=base_areas(r)
        self.assertEqual([(s["form"],s["level_min"]) for s in a[0]["slots"]],[(26,19),(27,19),(26,20),(27,20)])
    def test_base(self):
        r={f:[] for f in set(GROUND)|set(METHODS.values())}
        r["zoneID"]=385
        r["ground_mons"]=[dict(monsNo=422,minlv=20,maxlv=20)]*2
        a=base_areas(r)
        self.assertEqual([x["slot_type"] for x in a],[1,2,3,4,5])
        self.assertEqual(len(a[0]["slots"]),1)
        self.assertEqual(a[0]["slots"][0]["form"],1)
    def test_honey(self):
        d={"mistu":[dict(Normal=1,Rare=3,SuperRare=2),dict(Normal=2,Rare=1,SuperRare=4)]}
        a=additional(197,None,d,{197})
        self.assertEqual([s["species"] for s in a[0]["slots"]],[1,2,3,4])
    def test_zui_mask(self):
        r=zui_audit({"zui":[dict(zoneID=99,form=[int(i in UNOWN_COMMON) for i in range(28)])]})
        self.assertEqual(len(r[0]["calibrated_location_candidates"]["positive"]),11)
