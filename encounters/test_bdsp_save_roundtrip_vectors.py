import unittest
from bdsp_save_converter_evidence import roundtrip_vectors

class NativeRoundtripVectorTests(unittest.TestCase):
    def test_vector_coverage(self):
        rows=dict(roundtrip_vectors())
        self.assertEqual(len(rows),68)
        self.assertTrue(all(len(x)==64 for x in rows.values()))
        self.assertEqual(rows["all_zero"],bytes(64))
        self.assertEqual(rows["all_ff"],bytes([255])*64)
        for i in range(64):
            changed=[j for j,(a,b) in enumerate(zip(rows["pattern"],rows[f"byte_{i}"])) if a!=b]
            self.assertEqual(changed,[i])
        for unknown in (21,22,23,29,30,31):
            self.assertIn(f"byte_{unknown}",rows)
            self.assertIn(f"byte_{unknown+32}",rows)
if __name__=="__main__":unittest.main()
