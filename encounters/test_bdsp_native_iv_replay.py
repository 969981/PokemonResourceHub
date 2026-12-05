import unittest
from bdsp_native_iv_replay import reference

class IVReferenceTests(unittest.TestCase):
    def test_counts_and_draws(self):
        duplicates=0
        for seed in range(32):
            for count in range(6):
                r=reference(seed,count)
                self.assertEqual(len(r["iv"]),6)
                self.assertTrue(all(0<=v<=31 for v in r["iv"]))
                self.assertEqual(len(set(r["selected"])),count)
                self.assertTrue(all(r["iv"][p]==31 for p in r["selected"]))
                self.assertEqual(r["draw_bounds"].count(32),6-count)
                self.assertEqual(r["draw_bounds"].count(6),count+r["duplicate_draws"])
                duplicates+=r["duplicate_draws"]
        self.assertGreater(duplicates,0)
    def test_prefilled_zero_preserves_and_positive_resets(self):
        initial=[31,5,-1,17,-1,31]
        r=reference(0,0,initial)
        self.assertEqual([r["iv"][i] for i in (0,1,3,5)],[31,5,17,31])
        self.assertEqual(r["draw_bounds"],[32,32])
        self.assertEqual(reference(0,3,initial),reference(0,3,[-1]*6))
        self.assertEqual(initial,[31,5,-1,17,-1,31])
    def test_unsupported_count(self):
        for n in (-1,6,7):
            with self.assertRaises(ValueError):reference(0,n)

if __name__=="__main__":unittest.main()
