import struct
import unittest
from bdsp_roaming_save_provenance import direct_refs,owner_of,fix_parameter_chain,nested_type_chain

class RoamingSaveProvenanceTests(unittest.TestCase):
    def test_forward_and_backward_branches(self):
        code=struct.pack("<IIII",0x94000003,0xd503201f,0x17fffffe,0xd65f03c0)
        self.assertEqual(list(direct_refs(code,0x1000,{0x1000,0x100c})),[
            dict(site=0x1000,target=0x100c,operation="bl"),
            dict(site=0x1008,target=0x1000,operation="b")])
    def test_owner_is_candidate(self):
        targets={0x1000:[{"name":"A"}],0x3000:[{"name":"B"}]}
        self.assertIsNone(owner_of(0xffc,sorted(targets),targets))
        self.assertIsNone(owner_of(0x2000,sorted(targets),targets))
        self.assertEqual(owner_of(0x1004,sorted(targets),targets),
            dict(entry=0x1000,offset=4,aliases=targets[0x1000],function_boundary_verified=False))
    def test_two_seed_callers_and_operand_drift(self):
        def window(entry,ops,read,call):
            return dict(rva=entry,operands=[dict(site=s,operation=o,operands=a) for s,o,a in ops],
                direct_calls=[dict(site=read,target=32542224),dict(site=call,target=46389568)])
        normal=window(24761616,[
            (24763656,"add","x1, sp, #0xd0"),(24764128,"ldr","w26, [sp, #0xe8]"),
            (24764132,"ldr","w27, [sp, #0xe0]"),(24764140,"ldur","x28, [sp, #0xd4]"),
            (24764188,"mov","w2, w27"),(24764196,"mov","w5, w26"),
            (24764200,"mov","x6, x28"),(24764204,"mov","w7, #3")],24763672,24764208)
        sweet=window(24786208,[
            (24787496,"sub","x1, x29, #0xa0"),(24787676,"ldur","w26, [x29, #-0x88]"),
            (24787680,"ldur","w27, [x29, #-0x90]"),(24787688,"ldur","x28, [x29, #-0x9c]"),
            (24787728,"mov","w2, w27"),(24787740,"mov","w5, w26"),
            (24787744,"mov","x6, x28"),(24787748,"mov","w7, #3")],24787512,24787752)
        root=dict(rva=46389568,aliases=[dict(name="CreateFixPokeParam",type_name="EncountTools",
            is_static=True,parameters=[dict(ordinal=i) for i in range(8)])],
            sha256="fixture",window_bytes=4,operands=[],direct_calls=[])
        result=fix_parameter_chain([normal,sweet,root])
        self.assertEqual(len(result["callers"]),2)
        self.assertEqual(result["callers"][0]["seed_argument_ordinal"],6)
        self.assertFalse(result["callee_seed_forwarding_verified"])
        sweet["operands"][-1]["operands"]="w7, #2"
        with self.assertRaises(ValueError):fix_parameter_chain([normal,sweet,root])
    def test_nested_type_chain_and_duplicate_rejection(self):
        raw=bytearray(1024)
        strings=b"\0Outer\0Coroutine\0Inner\0"
        raw[200:200+len(strings)]=strings
        for header,offset,size in ((24,200,len(strings)),(48,256,32),(128,300,8),(160,400,276)):
            struct.pack_into("<II",raw,header,offset,size)
        struct.pack_into("<i",raw,260,2)
        for i,name in enumerate((1,7,17)):
            p=400+92*i
            struct.pack_into("<II",raw,p,name,0)
            struct.pack_into("<i",raw,p+52,i if i<2 else -1)
            struct.pack_into("<H",raw,p+76,int(i<2))
        struct.pack_into("<ii",raw,300,1,2)
        chain=nested_type_chain(raw,0,3)
        self.assertEqual([t["name"] for t in chain],["Inner","Coroutine","Outer"])
        struct.pack_into("<i",raw,304,1)
        with self.assertRaises(ValueError):nested_type_chain(raw,0,3)
    def test_unaligned_text_rejected(self):
        with self.assertRaises(ValueError):list(direct_refs(bytes(3),0,set()))
if __name__=="__main__":unittest.main()
