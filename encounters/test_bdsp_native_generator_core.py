import unittest
from bdsp_native_generator_core import generate_prefix,cases
from bdsp_native_seeded_rng import NativeSeededRng
from bdsp_native_pid_replay import PID_NORMAL

class NativePrefixTests(unittest.TestCase):
    def test_case_count_and_invariants(self):
        vectors=list(cases())
        self.assertEqual(len(vectors),216)
        for seed,p in vectors:
            rng=NativeSeededRng(seed);ref=NativeSeededRng(seed)
            r=generate_prefix(rng,**p)
            for _ in range(r["raw_draws"]):ref.next_uint()
            for bound in r["bounds"]:ref.get_rand(bound)
            self.assertEqual(r["state"],[ref.s0,ref.s1])
            self.assertGreaterEqual(r["iv"].count(31),p["guarantees"])
            self.assertEqual(r["level"],min(p["level"],100))
            self.assertIn(r["ability"],(0,1,2))
    def test_forced_pid_not_exposed_as_accepted(self):
        _,p=next(cases())
        p["pid"]=PID_NORMAL
        with self.assertRaises(ValueError):generate_prefix(NativeSeededRng(0),**p)
    def test_input_validation_does_not_consume(self):
        _,p=next(cases());p["ability"]=253
        rng=NativeSeededRng(0);before=(rng.s0,rng.s1)
        with self.assertRaises(ValueError):generate_prefix(rng,**p)
        self.assertEqual((rng.s0,rng.s1),before)

if __name__=="__main__":unittest.main()
