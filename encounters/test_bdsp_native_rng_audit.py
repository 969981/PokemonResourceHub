import importlib.util
import struct
import unittest

@unittest.skipUnless(importlib.util.find_spec("capstone"),"capstone not installed")
class NativeRngAuditTests(unittest.TestCase):
    def test_structural_loop_and_indexed_access(self):
        from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
        from bdsp_native_rng_audit import audit_window
        # mov w0,#6; bl +12; cbnz w0,-4; ret; ret
        words=[0x528000c0,0x94000003,0x35ffffe0,0xd65f03c0,0xd65f03c0]
        md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
        r=audit_window(list(md.disasm(struct.pack("<5I",*words),0x1000)),{0x1010:["Random.GetValue"]})
        self.assertEqual(r["immediates"][0]["values"],[6])
        self.assertEqual(r["calls"][0]["aliases"],["Random.GetValue"])
        self.assertEqual(r["branches"][0]["target"],0x1004)
        self.assertTrue(r["branches"][0]["back_edge"])

    def test_rng_bound_regression(self):
        from bdsp_native_rng_audit import FIX,observed_rng_limits
        calls=[dict(site=i,target=38405168,register_origins={"x1":["imm",v]}) for i,v in enumerate((6,25,32))]
        prior=dict(windows=[dict(rva=FIX,calls=calls)])
        self.assertEqual([r["bound_argument"] for r in observed_rng_limits(prior)],[6,25,32])
        calls[-1]["register_origins"]["x1"]=["imm",31]
        with self.assertRaises(ValueError):observed_rng_limits(prior)

if __name__=="__main__":unittest.main()
