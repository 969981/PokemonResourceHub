import unittest
from resourcehub.mapping.pkhex_special import classify_special
from resourcehub.mapping.pkhex_selection import select_base
from resourcehub.importers.home import safe_path
from tempfile import TemporaryDirectory
from pathlib import Path

class V03(unittest.TestCase):
    def test_special(self):
        self.assertEqual(classify_special("b_892_1_gmaxs"),("gigantamax",892,1,1,"b"))
        self.assertEqual(classify_special("a_490_e")[0],"manaphy_egg")
        self.assertEqual(classify_special("b_249x")[0],"shadow_lugia")
        self.assertEqual(classify_special("b_249xs"),("shadow_lugia",249,None,1,"b"))
        self.assertEqual(classify_special("b_0")[0],"empty_slot")
        self.assertIsNone(classify_special("b_25"))
    def test_fallback(self):
        args=dict(species=6,form=1,gender=0,argument=0,style="a",context="Gen9",shiny=True)
        self.assertEqual(select_base({"b_6_1s"},**args),("b_6_1s","direct"))
        self.assertEqual(select_base({"a_6_1"},**args),("a_6_1","normal_fallback"))
        self.assertEqual(select_base({"a_6"},**args),("a_6","unknown_form_overlay"))
        self.assertEqual(select_base(set(),**args),("b_unknown","unknown"))
    def test_safe_path(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            for rel in ("../outside.png","/a.png","C:/a.png","a.txt"):
                with self.assertRaises(ValueError): safe_path(root,rel)

    def test_home_native_domains(self):
        from resourcehub.importers.home_extras import origin_generation, native_pairs, native_array
        self.assertEqual([origin_generation(x) for x in (34,44,47,50,52,57,53)],[4,6,8,9,10,11,2])
        self.assertEqual(native_pairs('const A:[(&str,&str);1]=[("a","x.png"),];',"A",1),[("a","x.png")])
        self.assertEqual(native_array("const X:[u8;2]=[1,2];","X",2),[1,2])
