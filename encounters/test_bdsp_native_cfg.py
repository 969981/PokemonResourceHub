import unittest
from bdsp_native_cfg import graph

class CfgTests(unittest.TestCase):
    def test_branch_skips_unreachable_call(self):
        w=dict(name="sample",rva=16,instructions=[
            dict(rva=16,mnemonic="b",operands="#0x18"),
            dict(rva=20,mnemonic="bl",operands="#0x80"),
            dict(rva=24,mnemonic="ret",operands="")],
            direct_calls=[dict(site=20,target=128)])
        r=graph(w)
        self.assertEqual(r["reachable_instructions"],2)
        self.assertEqual(r["reachable_direct_calls"],[])
        self.assertFalse(r["boundary_verified"])
if __name__=="__main__":
    unittest.main()
