import unittest
from bdsp_native_seeded_rng import NativeSeededRng
from bdsp_native_size_gender_replay import gender_reference,size_reference,size_dispatch,SIZE_BRANCHES,BRANCH_BASE

class SizeGenderTests(unittest.TestCase):
    def test_fixed_gender(self):
        rng=NativeSeededRng(0);before=(rng.s0,rng.s1)
        for ratio,expected in ((0,0),(254,1),(255,2)):
            self.assertEqual(gender_reference(rng,ratio),(expected,[]))
            self.assertEqual((rng.s0,rng.s1),before)
    def test_gender_bounds(self):
        for ratio in range(1,254):
            a=NativeSeededRng(0);b=NativeSeededRng(0)
            self.assertEqual(gender_reference(a,ratio),(int(b.get_rand(253)+1<ratio),[253]))
            self.assertEqual((a.s0,a.s1),(b.s0,b.s1))
    def test_dispatch(self):
        table=bytes((t-BRANCH_BASE)//4 for t in SIZE_BRANCHES)
        dispatch,targets=size_dispatch(table)
        self.assertEqual(set(targets),set(SIZE_BRANCHES))
        for value,(bounds,offset) in dispatch.items():
            a=NativeSeededRng(0);b=NativeSeededRng(0)
            self.assertEqual(size_reference(a,value,dispatch),(sum(b.get_rand(n) for n in bounds)+offset,bounds))
            self.assertEqual((a.s0,a.s1),(b.s0,b.s1))
        with self.assertRaises(ValueError):size_dispatch(bytes(6))
    def test_size_fixed(self):
        rng=NativeSeededRng(0);before=(rng.s0,rng.s1)
        for v in (0,255,32768,65535):
            self.assertEqual(size_reference(rng,v,{}),(v,[]))
            self.assertEqual((rng.s0,rng.s1),before)
        with self.assertRaises(ValueError):size_reference(rng,262,{})

if __name__=="__main__":unittest.main()
