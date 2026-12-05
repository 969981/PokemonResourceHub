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

    def test_array_rng_store_and_read_comparison(self):
        from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
        from bdsp_native_rng_audit import IV_START,array_trace
        start=IV_START
        # mov x19,x0; ldr x20,[x19,#72]; bl GetRand;
        # str w0,[x20,#32]; ldr w1,[x20,#32]; cmp w1,#31; b.eq next; ret
        target=38405168
        bl=0x94000000|(((target-(start+8))//4)&0x3ffffff)
        words=[0xaa0003f3,0xf9402674,bl,0xb9002280,0xb9402281,0x71007c3f,0x54000020,0xd65f03c0]
        md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
        r=array_trace(list(md.disasm(struct.pack("<8I",*words),start)),start)
        self.assertEqual(r["accesses"][0]["base_origin"],("array","pFixSpec",0))
        self.assertEqual(r["accesses"][0]["source_origins"],[("rng_result_site",start+8,target)])
        self.assertEqual(r["comparisons"][0]["origins"],[("array_read_site",start+16),("imm",31)])
        self.assertEqual(r["comparisons"][0]["following_branch"],"b.eq")
        self.assertFalse(r["array_deduplication_verified"])

    def test_pinned_callsite_contract(self):
        from bdsp_native_rng_audit import verify_rng_call_sites
        seeded=(33897436,33897616,33897672,33897732,33897792,33897852,33897912,33898656)
        rows=[dict(site=s,target=38405168,bound_argument=6 if s==33897436 else 25 if s==33898656 else 32) for s in seeded]
        rows.extend([dict(site=33897512,target=38404624,bound_argument=6),dict(site=33898672,target=38404624,bound_argument=25)])
        self.assertEqual(len(verify_rng_call_sites(rows)),10)
        rows[0]["site"]+=4
        with self.assertRaises(ValueError):verify_rng_call_sites(rows)

if __name__=="__main__":unittest.main()
