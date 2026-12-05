import importlib.util
import struct
import unittest
from bdsp_roaming_constant_flow import CREATE,verify_raw_call_contract

class GeneratorContractTests(unittest.TestCase):
    def test_exact_raw_contract(self):
        regs={"x0":[481,488],"x1":[50],"x2":[0],"x3":[1],"x4":[0],"x5":[255],"x6":[65535],"x7":[255]}
        stack={"stack:0:2":[65535],"stack:8:2":[0],"stack:16:2":[0],"stack:24:1":[3]}
        rows=[dict(method=m,observations=[dict(target=CREATE,site=s,register_candidates=regs.copy(),stack_candidates=stack.copy())]) for m,s in (("EvCmdAddMovePoke",46654380),("FukkatuMvPoke",32545780))]
        ref=[dict(flawless_iv_count=3),dict(flawless_iv_count=3)]
        self.assertEqual([x["raw_parameter_coverage"] for x in verify_raw_call_contract(rows,ref)],[12,12])
        rows[1]["observations"][0]["stack_candidates"]["stack:24:1"]=[2]
        with self.assertRaises(ValueError):
            verify_raw_call_contract(rows,ref)

    @unittest.skipUnless(importlib.util.find_spec("capstone"),"capstone not installed")
    def test_frame_relative_argument_origin(self):
        from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
        from bdsp_roaming_generator_audit import origin_trace
        start=0x1000
        # sub sp,sp,#32; ldrb w19,[sp,#56]; mov w0,w19; bl +4; ret
        words=[0xd10083ff,0x3940e3f3,0x2a1303e0,0x94000001,0xd65f03c0]
        md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
        report=origin_trace(list(md.disasm(struct.pack("<5I",*words),start)),start)
        self.assertEqual(report["entry_stack_load_candidates"][0]["parameter"],"talentVNum")
        self.assertEqual(report["calls"][0]["argument_origins"]["x0"],"talentVNum")

    @unittest.skipUnless(importlib.util.find_spec("capstone"),"capstone not installed")
    def test_allocation_field_origin(self):
        from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
        from bdsp_roaming_generator_audit import origin_trace
        start=2817104-0x100
        # mov w19,w5; bl candidate allocator; mov x20,x0;
        # strb w19,[x20,#16]; mov x1,x20; bl next; ret
        words=[0x2a0503f3,0x9400003f,0xaa0003f4,0x39004293,0xaa1403e1,0x94000001,0xd65f03c0]
        md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
        report=origin_trace(list(md.disasm(struct.pack("<7I",*words),start)),start)
        self.assertEqual(report["object_store_candidates"],[dict(site=start+12,allocation_site=start+4,offset=16,width=1,origin=("arg","sex"))])
        self.assertEqual(report["calls"][1]["allocation_argument_candidates"]["x1"],start+4)

if __name__=="__main__":
    unittest.main()
