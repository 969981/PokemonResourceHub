import unittest
from bdsp_native_rare_type_replay import force_type,preserve_type,rare_type,vectors
from bdsp_native_identity_replay import shiny_xor

class NativeRareTypeTests(unittest.TestCase):
    def test_type_boundaries(self):
        self.assertEqual([rare_type(x) for x in (0,1,15,16,65535)],[2,1,1,0,0])
    def test_force(self):
        rows=list(vectors());self.assertEqual(len(rows),240)
        for tid,pid,kind in rows:
            revised=force_type(tid,pid,kind)
            self.assertEqual(rare_type(shiny_xor(tid,revised)),kind)
            self.assertEqual(revised&65535,pid&65535)
        with self.assertRaises(ValueError):force_type(0,0,3)
    def test_preserve_reference(self):
        # All 9 transitions among original and new shiny categories.
        for original in (0,1,16):
            for new in (0,1,16):
                pid=0x12345678
                folded=(pid>>16)^(pid&65535)
                fake=folded^original
                actual=folded^new
                revised=preserve_type(fake,pid,actual)
                self.assertEqual(rare_type(shiny_xor(actual,revised)),rare_type(original))
                if rare_type(original)==rare_type(new):self.assertEqual(revised,pid)
if __name__=="__main__":unittest.main()
