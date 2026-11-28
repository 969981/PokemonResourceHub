import unittest
from resourcehub.mapping.sv_item_selector_audit import analyze_c,arm_field

class SelectorAuditTests(unittest.TestCase):
    def test_offsets_and_calls(self):
        row,calls=analyze_c("x = *(long *)(param_1 + 0x1b50);\nFUN_02112f54(x);\nchar *p = \"item_dummy\";",0x100000)
        self.assertEqual(row["offset_lines"],{"0x1b50":[1]})
        self.assertEqual(row["path_lines"],[3])
        self.assertIn(0x02112f54,calls)
    def test_decimal_and_scaled_array(self):
        row,_=analyze_c("x = param_1 + 6960;\ny = ptr[0x36a];",0x100000)
        self.assertIn("0x1b30",row["offset_lines"])
        self.assertIn("0x1b50",row["offset_lines"])
    def test_arm_immediate(self):
        self.assertEqual(arm_field(0xf9400000|((0x1b50//8)<<10)),0x1b50)
        self.assertEqual(arm_field(0xb9000000|((0x1b30//4)<<10)),0x1b30)
        self.assertIsNone(arm_field(0xd65f03c0))
    def test_unrelated(self):
        self.assertIsNone(analyze_c("return 0;",0x100000)[0])


class ReflectionStringTests(unittest.TestCase):
    def test_reflection_string_candidate(self):
        from resourcehub.mapping.sv_item_reflection_audit import classify
        tags=classify("bsearch(x,y,z,4,PTR_LAB_047d5600); if (*p == '\\r') {}")
        self.assertTrue(tags["reflection"])
        self.assertTrue(tags["string_type13"])
        self.assertFalse(tags["icon_anchor"])
    def test_type13_not_sufficient(self):
        from resourcehub.mapping.sv_item_reflection_audit import classify
        tags=classify("if (x == 0xd) return 0;")
        self.assertFalse(tags["reflection"])
        self.assertTrue(tags["string_type13"])
    def test_lookup_consumer(self):
        from resourcehub.mapping.sv_item_reflection_audit import classify
        self.assertTrue(classify("FUN_018dc090(out, owner, id);")["lookup_call"])
