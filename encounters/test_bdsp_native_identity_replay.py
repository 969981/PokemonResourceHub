import unittest
from bdsp_native_identity_replay import shiny_xor,predicate_vectors,classify_predicate

class NativeIdentityTests(unittest.TestCase):
    def test_threshold_discrimination(self):
        rows=[dict(tid=tid,pid=pid,status="returned",actual=int(shiny_xor(tid,pid)<16))
            for tid,pid in predicate_vectors()]
        self.assertEqual(len(rows),40)
        self.assertEqual(classify_predicate(rows),[16])
        rows[-1]["status"]="instruction_limit"
        self.assertEqual(classify_predicate(rows),[])
    def test_xor_boundaries(self):
        self.assertEqual(shiny_xor(0x12345678,0x12345678),0)
        self.assertEqual(shiny_xor(0,0x00100000),16)
        self.assertEqual(shiny_xor(0xffffffff,0xffffffff),0)
    def test_no_false_acceptance(self):
        self.assertEqual(classify_predicate([]),[])
        self.assertEqual(classify_predicate([dict(status="returned",actual=0,tid=0,pid=0)]),[])

if __name__=="__main__":unittest.main()
