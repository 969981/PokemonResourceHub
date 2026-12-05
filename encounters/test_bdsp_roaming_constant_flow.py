import unittest
from bdsp_roaming_constant_flow import merge,reg,solve,compare_reference,CREATE
import importlib.util
import struct

class ConstantFlowTests(unittest.TestCase):
    def test_merge_drops_unknown(self):
        self.assertEqual(merge({"x0":frozenset([481]),"x1":frozenset([50])},{"x0":frozenset([488])}),{"x0":frozenset([481,488])})
    def test_merge_limit(self):
        self.assertEqual(merge({"x0":frozenset(range(8))},{"x0":frozenset([8])}),{})
    def test_register_alias(self):
        self.assertEqual(reg("w19"),"x19")
    @unittest.skipUnless(importlib.util.find_spec("capstone"),"capstone not installed")
    def test_paired_stack_store(self):
        from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
        start=CREATE-0x100
        # mov w8,#3; mov w9,#65535; stp w8,w9,[sp]; bl CREATE
        words=[0x52800068,0x529fffe9,0x290027e8,0x94000000|((CREATE-(start+12))//4),0xd65f03c0]
        md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
        md.detail=True
        report=solve(list(md.disasm(struct.pack("<5I",*words),start)),start)
        self.assertEqual(report["observations"][0]["stack_candidates"],{"stack:0:4":[3],"stack:4:4":[65535]})

    def test_reference_comparison_does_not_invent_native_fields(self):
        reference=[dict(species=s,level=50,flawless_iv_count=3,location=197) for s in (481,488)]
        call=dict(target=CREATE,site=123,register_candidates={"x0":[481,488],"x1":[50]},stack_candidates={})
        rows=[dict(method=m,observations=[call]) for m in ("EvCmdAddMovePoke","FukkatuMvPoke")]
        report=compare_reference(rows,reference)
        self.assertEqual(len(report["comparisons"]),4)
        self.assertFalse(report["native_generation_verified"])
        for row in report["comparisons"]:
            self.assertTrue(row["level_singleton_match"])
            self.assertEqual(row["stack_argument_candidates"]["talentVNum"],[])
            self.assertFalse(row["location_native_verified"])
        call["register_candidates"]["x1"]=[50,60]
        with self.assertRaises(ValueError):
            compare_reference(rows,reference)

if __name__=="__main__":
    unittest.main()
