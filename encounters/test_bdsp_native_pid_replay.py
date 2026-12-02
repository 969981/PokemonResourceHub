import unittest
from bdsp_native_pid_replay import correct_normal,correct_rare,identity_reference,PID_RANDOM,PID_RARE,PID_NORMAL
from bdsp_native_identity_replay import predicate_vectors,shiny_xor,MASK64
from bdsp_native_seeded_rng import NativeSeededRng

class NativePIDTests(unittest.TestCase):
    def test_corrections(self):
        for tid,pid in predicate_vectors():
            normal=correct_normal(tid,pid);rare=correct_rare(tid,pid)
            self.assertGreaterEqual(shiny_xor(tid,normal),16)
            self.assertLess(shiny_xor(tid,rare),16)
            self.assertEqual(normal&0xffff,pid&0xffff)
            self.assertEqual(rare&0xffff,pid&0xffff)
            if shiny_xor(tid,pid)>=16:self.assertEqual(normal,pid)
            else:self.assertEqual(rare,pid)
    def test_identity_and_retry_consumption(self):
        rng=NativeSeededRng(0);reference=NativeSeededRng(0)
        first,second=reference.next_uint(),reference.next_uint()
        self.assertEqual(identity_reference(rng,MASK64,MASK64,PID_RANDOM,0),(first,second,PID_RANDOM,[]))
        self.assertEqual((rng.s0,rng.s1),(reference.s0,reference.s1))
        rng=NativeSeededRng(0)
        self.assertEqual(identity_reference(rng,0,second,PID_RANDOM,4),(0,second,second,[first,second]))
        self.assertEqual((rng.s0,rng.s1),(reference.s0,reference.s1))
    def test_forced_modes(self):
        for mode,ref in ((PID_NORMAL,correct_normal),(PID_RARE,correct_rare)):
            rng=NativeSeededRng(0);raw=NativeSeededRng(0).next_uint()
            self.assertEqual(identity_reference(rng,0,123,mode,0),(0,123,ref(123,raw),[raw]))

if __name__=="__main__":unittest.main()
