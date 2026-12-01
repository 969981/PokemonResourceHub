import unittest
from bdsp_native_seeded_rng import seed_state,NativeSeededRng

class SeededRngTests(unittest.TestCase):
    def test_known_splitmix_zero_seed(self):
        self.assertEqual(seed_state(0),(0xe220a8397b1dcdaf,0x6e789e6aa1b965f4))
    def test_seed_and_bound_validation(self):
        for seed in (-1,1<<64):
            with self.assertRaises(ValueError):NativeSeededRng(seed)
        rng=NativeSeededRng(0)
        before=(rng.s0,rng.s1)
        for bound in (0,-1,1<<32):
            with self.assertRaises(ValueError):rng.get_rand(bound)
        self.assertEqual((rng.s0,rng.s1),before)
    def test_modulo_sequence(self):
        a=NativeSeededRng(0x12345678);b=NativeSeededRng(0x12345678)
        for bound in (6,25,32,1,0xffffffff)*20:
            self.assertEqual(a.get_rand(bound),b.next_uint()%bound)
            self.assertEqual((a.s0,a.s1),(b.s0,b.s1))

if __name__=="__main__":unittest.main()
