import unittest
from bdsp_roaming_save_identity import static_slot,field_operand
class IdentityTests(unittest.TestCase):
    def test_static_slot(self):
        rows=[dict(name="a",is_static=True,offset=132),dict(name="b",is_static=False,offset=132),dict(name="c",is_static=True,offset=136)]
        self.assertEqual(static_slot(rows),rows[:1])
    def test_no_stack_fields(self):
        self.assertTrue(field_operand("w8, [x8, #0x84]"))
        self.assertFalse(field_operand("w8, [sp, #0x84]"))
        self.assertFalse(field_operand("w8, [x8, #0x80]"))
