import unittest
from bdsp_roaming_status_store_audit import store_shape,synthetic_registers,branch_destination

class StatusStoreTests(unittest.TestCase):
    def test_branch_destination(self):
        self.assertEqual(branch_destination("#0x2c3c78c"),0x2c3c78c)
        for s in ("0x2c3c78c","#bad","#0x"):
            with self.assertRaises(ValueError):branch_destination(s)
    def test_indexed(self):
        s=store_shape("w26, [x8, x23]")
        for i in range(3):
            args,extra,offset=synthetic_registers(s,i,3,0x100000000)
            self.assertEqual(offset,0x3c+0x20*i)
            self.assertEqual(extra["x23"],offset)
            self.assertEqual(extra["x26"],3)
    def test_immediate(self):
        s=store_shape("w20, [x8, #0x3c]")
        _,extra,offset=synthetic_registers(s,2,1,0x100000000)
        self.assertEqual(extra["x8"],0x100000040)
        self.assertEqual(offset,0x7c)
    def test_unsupported(self):
        self.assertIsNone(store_shape("w8, [x8, #0x3c]"))
        self.assertIsNone(store_shape("w15, [x8, #0x3c]"))
        self.assertIsNone(synthetic_registers(store_shape("w20, [x8, #0x20]"),0,1,0))
