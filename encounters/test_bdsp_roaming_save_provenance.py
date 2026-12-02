import struct
import unittest
from bdsp_roaming_save_provenance import direct_refs,owner_of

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
    def test_unaligned_text_rejected(self):
        with self.assertRaises(ValueError):list(direct_refs(bytes(3),0,set()))
if __name__=="__main__":unittest.main()
