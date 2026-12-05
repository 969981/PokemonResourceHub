import importlib.util
import struct
import unittest

@unittest.skipUnless(importlib.util.find_spec("capstone"),"capstone not installed")
class NativeGeneratorFieldTests(unittest.TestCase):
    def test_field_to_call_and_result_to_store(self):
        from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
        from bdsp_native_generator_fields import provenance
        # mov x19,x0; ldrb w0,[x19,#84]; bl 0x1010;
        # strb w0,[x19,#84]; ret
        words=[0xaa0003f3,0x39415260,0x94000002,0x39015260,0xd65f03c0]
        md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
        r=provenance(list(md.disasm(struct.pack("<5I",*words),0x1000)),0x1000,
            {"x0":("object","spec")},{0x1010:["Random.GetValue"]})
        self.assertEqual(r["calls"][0]["register_origins"]["x0"],("field_read","spec",84,0x1004))
        self.assertEqual(r["accesses"][-1]["source_origins"],[("call_result_candidate",0x1008,0x1010)])

    def test_offset_table_anchor_gate(self):
        from bdsp_native_generator_fields import ANCHORS,offset_candidates
        nt=8; data=bytearray(1024);base=0x1000
        address=base+80; table=base+256;sizes=base+384;row=base+512;sizerow=base+640
        for off,v in ((80,nt),(88,table),(96,nt),(104,sizes),(256+8*2,row),(384+8*2,sizerow)):
            struct.pack_into("<Q",data,off,v)
        struct.pack_into("<6i",data,512,*ANCHORS.values())
        struct.pack_into("<I",data,640,96)
        class Fake:
            segments=[{},dict(rva=base,data=data)]
            def read(self,va,n):
                at=va-base
                if at<0 or at+n>len(data):raise ValueError("bounds")
                return data[at:at+n]
            def u64(self,va):return struct.unpack("<Q",self.read(va,8))[0]
            ptr=u64
        typ=dict(type_index=2,fields=[dict(name=k) for k in ANCHORS])
        r=offset_candidates(Fake(),nt,typ)
        self.assertEqual(len(r),1)
        self.assertEqual(r[0]["anchor_matches"],6)
        struct.pack_into("<i",data,512,0)
        self.assertEqual(offset_candidates(Fake(),nt,typ),[])

if __name__=="__main__": unittest.main()
