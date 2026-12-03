import unittest
import struct
from bdsp_roaming_global_slot_xref import adrp_page,ldr64,page_refs
class SlotXrefTests(unittest.TestCase):
    def test_page(self):
        self.assertEqual(adrp_page(0x90000008,0x1234),(0x1000,8))
        self.assertEqual(adrp_page(0xf0ffffe8,0x1234),(0,8))
        self.assertIsNone(adrp_page(0xd503201f,0x1234))
    def test_load(self):
        self.assertEqual(ldr64(0xf9400000|(0x18//8)<<10|8<<5|9),(9,8,0x18))
        self.assertIsNone(ldr64(0xb9400000))
    def test_refs(self):
        words=[0x90000008,0xf9400000|(0x18//8)<<10|8<<5|9]
        rows=list(page_refs(struct.pack("<II",*words),0x1000,{0x1018:"test"}))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["slot"],0x1018)
