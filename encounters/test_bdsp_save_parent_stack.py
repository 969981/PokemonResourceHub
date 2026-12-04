import unittest
from bdsp_save_converter_evidence import stack_reservation
from bdsp_native_rng_replay import OBJ,STACK,PAGE,execute

class ParentStackTests(unittest.TestCase):
    def test_extent(self):
        self.assertEqual(stack_reservation(0x410,16),0x420)
        self.assertEqual(stack_reservation(0x48,16),0x60)
        self.assertGreaterEqual(stack_reservation(0x410,8),0x418)
        with self.assertRaises(ValueError):stack_reservation(4096,16)
    def test_stack_store_regression(self):
        # STR XZR,[SP,#0x410]; stop at the next instruction.
        # This synthetic instruction deliberately reproduces the old stack limit.
        import struct
        code=struct.pack("<II",0xf9000000|((0x410//8)<<10)|(31<<5)|31,0xd503201f)
        root=0x200000
        obj=bytes([0xa5])*128
        old,after=execute({root:code},root,obj,(0,0,0),stop_before=root+4,entry_stack_bytes=1024)
        self.assertNotEqual(old["status"],"reached_boundary")
        new,after=execute({root:code},root,obj,(0,0,0),stop_before=root+4,entry_stack_bytes=stack_reservation(0x410,8))
        self.assertEqual(new["status"],"reached_boundary")
        self.assertEqual(after,obj)
if __name__=="__main__":unittest.main()
