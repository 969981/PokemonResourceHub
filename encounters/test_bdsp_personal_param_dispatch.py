import unittest
from bdsp_personal_param_dispatch import BASE,COUNT,dispatch,leaf,evaluate

def instructions(*ops):
    return [dict(site=BASE+4*i,operation=op,operands=arg) for i,(op,arg) in enumerate(ops)]

class PersonalParamDispatchTests(unittest.TestCase):
    def test_table_controls_target_not_ordinal(self):
        ops=instructions(("ldp","x29, x30, [sp], #0x10"),("ret",""),
            ("ldrh","w0, [x8, #0x34]"),("ldp","x29, x30, [sp], #0x10"),("ret",""))
        table=bytes([2,0]*55);rows=dispatch(table,ops)
        self.assertEqual(len(rows),COUNT)
        self.assertEqual(rows[0]["offset"],0x34)
        self.assertEqual(rows[1]["kind"],"constant")
        obj=bytearray(128);obj[0x34:0x36]=bytes((0x34,0x12))
        self.assertEqual(evaluate(rows[0],obj),0x1234)
        self.assertEqual(evaluate(rows[1],obj),0)
    def test_bitfield(self):
        ops=instructions(("ldrh","w8, [x8, #0x26]"),("ubfx","w0, w8, #0xa, #2"),
            ("ldp","x29, x30, [sp], #0x10"),("ret",""))
        row=leaf(ops,BASE);self.assertEqual(row["kind"],"bitfield")
        obj=bytearray(128);obj[0x27]=0x0c
        self.assertEqual(evaluate(row,obj),3)
    def test_assertion_not_accepted(self):
        ops=instructions(("mov","w0, wzr"),("bl","#0x1234"),("ret",""))
        self.assertEqual(leaf(ops,BASE)["kind"],"unresolved")
        with self.assertRaises(ValueError):dispatch(bytes([255])*COUNT,ops)
        with self.assertRaises(ValueError):dispatch(bytes(1),ops)
if __name__=="__main__":unittest.main()
