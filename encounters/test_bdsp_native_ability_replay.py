import unittest
from bdsp_native_ability_replay import ability_index,reference
from bdsp_native_seeded_rng import NativeSeededRng

class AbilityReferenceTests(unittest.TestCase):
    def test_preserve_explicit_index(self):
        for value in (0,1,2,253):
            rng=NativeSeededRng(42);before=(rng.s0,rng.s1)
            self.assertEqual(ability_index(rng,value),(value,[]))
            self.assertEqual((rng.s0,rng.s1),before)

    def test_sentinel_consumption(self):
        for seed in range(32):
            for value,bound in ((254,3),(255,2)):
                rng=NativeSeededRng(seed);other=NativeSeededRng(seed)
                expected=other.get_rand(bound)
                self.assertEqual(ability_index(rng,value),(expected,[bound]))
                self.assertEqual((rng.s0,rng.s1),(other.s0,other.s1))

    def test_combined_state(self):
        for seed in range(16):
            a=reference(seed,3,[-1]*6,0)
            b=reference(seed,3,[-1]*6,254)
            self.assertEqual(a["iv"],b["iv"])
            self.assertEqual(b["bounds"],a["bounds"]+[3])
            self.assertNotEqual(a["state"],b["state"])

    def test_invalid_index(self):
        for value in (-1,256):
            with self.assertRaises(ValueError):ability_index(NativeSeededRng(0),value)

if __name__=="__main__":unittest.main()
