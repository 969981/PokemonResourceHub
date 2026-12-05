import unittest
from bdsp_native_traits_replay import nature_reference
from bdsp_native_seeded_rng import NativeSeededRng
class NativeTraitsTests(unittest.TestCase):
    def test_fixed_nature_preserves_state(self):
        rng=NativeSeededRng(42);before=(rng.s0,rng.s1)
        for value in range(25):
            self.assertEqual(nature_reference(rng,value),(value,[]))
            self.assertEqual((rng.s0,rng.s1),before)
    def test_random_nature_single_draw(self):
        for seed in range(32):
            rng=NativeSeededRng(seed);other=NativeSeededRng(seed)
            self.assertEqual(nature_reference(rng,-1),(other.get_rand(25),[25]))
            self.assertEqual((rng.s0,rng.s1),(other.s0,other.s1))
    def test_unsupported_values(self):
        for value in (-2,25,65535):
            with self.assertRaises(ValueError):nature_reference(NativeSeededRng(0),value)

if __name__=="__main__":unittest.main()
