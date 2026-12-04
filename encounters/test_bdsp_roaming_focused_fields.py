import unittest
from bdsp_roaming_focused_fields import accesses

class FocusedFieldTests(unittest.TestCase):
    def test_exact_offset(self):
        row={"instructions":[dict(site=4,operation="ldr",operands="x20, [x19, #0x820]"),
                             dict(site=8,operation="str",operands="x0, [x19, #0x820]"),
                             dict(site=12,operation="ldr",operands="x0, [x19, #0x824]"),
                             dict(site=16,operation="add",operands="x0, x19, #0x820")]}
        self.assertEqual([(r["site"],r["kind"],r["base_register"]) for r in accesses(row,0x820)],
                         [(4,"read","x19"),(8,"write","x19")])
    def test_index_store(self):
        row={"instructions":[dict(site=4,operation="str",operands="w8, [x19, #0x48]")]}
        self.assertEqual(accesses(row,0x48)[0]["kind"],"write")
if __name__=="__main__":unittest.main()
