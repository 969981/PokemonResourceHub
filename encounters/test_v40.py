import unittest
from bdsp_field_reconstruction_audit import native_slots,positive_unique,ground_policies

class TestFieldReconstructionAudit(unittest.TestCase):
    def test_dedup_preserves_order(self):
        r={"x":[dict(monsNo=2,minlv=3,maxlv=4),dict(monsNo=0,minlv=0,maxlv=0),
                dict(monsNo=2,minlv=3,maxlv=4),dict(monsNo=1,minlv=3,maxlv=4)]}
        self.assertEqual(native_slots(r,("x",)),[(2,3,4),(1,3,4)])
        self.assertEqual(len(native_slots(r,("x",),False)),3)
    def test_policy_space(self):
        p=ground_policies()
        self.assertEqual(len(p),65)
        self.assertEqual(len(set(p)),65)
        self.assertTrue(all(x[0]=="ground_mons" for x in p))
        self.assertEqual(positive_unique([2,0,2,1,-1]),[2,1])
