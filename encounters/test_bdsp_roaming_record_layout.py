import struct
import unittest
from bdsp_roaming_record_layout import type_entry,call_live_ins

class FakeNSO:
    def read(self,addr,n):
        return {100:struct.pack("<QI",200,0x1d<<16),200:struct.pack("<QI",12,0x11<<16)}[addr]
    def ptr(self,addr):return 200
class LayoutTests(unittest.TestCase):
    def test_array_element(self):
        self.assertEqual(type_entry(FakeNSO(),100,100)["element"]["definition_index"],12)
    def test_live_in(self):
        from bdsp_native_rng_replay import OBJ
        w={"operands":[{"site":4,"operation":"mov","operands":"w1, #3"},{"site":8,"operation":"ldr","operands":"x0, [x23, #0x20]"}]}
        self.assertEqual(call_live_ins(w,4,12)[0],{"x23":OBJ})
    def test_no_computed_base(self):
        w={"operands":[{"site":4,"operation":"mov","operands":"x23, x0"},{"site":8,"operation":"ldr","operands":"x0, [x23, #0x20]"}]}
        self.assertEqual(call_live_ins(w,4,12)[0],{})
