import unittest
from bdsp_roaming_seed_consumer import vectors,reference,CANONICAL,DIAGNOSTIC,MASK32,MASK64
from bdsp_native_seeded_rng import NativeSeededRng

class SeedConsumerTests(unittest.TestCase):
    def test_vectors(self):
        v=list(vectors())
        self.assertEqual(len(v),32)
        self.assertEqual(len(set(v)),32)
        self.assertEqual(sum(c for _,_,c in v),18)
    def test_uint32_max_is_not_random_sentinel(self):
        r=reference(MASK32,MASK64);rng=NativeSeededRng(MASK32)
        self.assertEqual(r["personal"],MASK32)
        self.assertEqual(r["trainer"],rng.next_uint())
        self.assertEqual(r["draws"],1)
    def test_full_width_sentinel(self):
        r=reference(MASK64,MASK64);rng=NativeSeededRng(MASK64)
        self.assertEqual((r["personal"],r["trainer"]),(rng.next_uint(),rng.next_uint()))
        self.assertEqual(r["draws"],2)
if __name__=="__main__":unittest.main()
