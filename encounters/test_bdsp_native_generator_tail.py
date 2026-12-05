import unittest
from bdsp_native_generator_tail import generate_tail,PersonalTraits,resolve_personal_traits
from bdsp_native_seeded_rng import NativeSeededRng

class NativeTailTests(unittest.TestCase):
    def test_order(self):
        dispatch={256:([129,128],0),261:([16],240)}
        rng=NativeSeededRng(0);ref=NativeSeededRng(0)
        n=ref.get_rand(25);h=ref.get_rand(129)+ref.get_rand(128);w=240+ref.get_rand(16)
        self.assertEqual(generate_tail(rng,nature=-1,friendship=70,height=256,weight=261,dispatch=dispatch),
            dict(nature=n,friendship=70,height=h,weight=w,bounds=[25,129,128,16],state=[ref.s0,ref.s1]))
    def test_fixed(self):
        rng=NativeSeededRng(0);before=[rng.s0,rng.s1]
        r=generate_tail(rng,nature=24,friendship=0,height=1,weight=255,dispatch={})
        self.assertEqual(r["bounds"],[])
        self.assertEqual(r["state"],before)
    def test_personal_adapter(self):
        rng=NativeSeededRng(0);before=[rng.s0,rng.s1]
        # Synthetic personal row, not evidence of any real species.
        p=PersonalTraits(1,255,70,(1,2,3))
        r=resolve_personal_traits(rng,form=0,sex=255,friendship=65535,ability=2,personal=p)
        self.assertEqual((r["sex"],r["friendship"],r["ability_id"]),(2,70,3))
        self.assertEqual(r["state"],before)
        self.assertFalse(r["lookup_verified"])
    def test_unresolved_lookup_rejected(self):
        with self.assertRaises(ValueError):
            generate_tail(NativeSeededRng(0),nature=-1,friendship=65535,height=0,weight=0,dispatch={})

if __name__=="__main__":unittest.main()
