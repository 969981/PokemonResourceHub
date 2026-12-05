import unittest
from bdsp_native_operand_audit import immediate,audit
class NativeOperandTests(unittest.TestCase):
    def test_immediate(self):
        self.assertEqual(immediate("w1, #0x27b"),("w1",635))
        self.assertEqual(immediate("x0, #-1"),("x0",-1))
        self.assertIsNone(immediate("w1, w2"))
if __name__=="__main__":
    unittest.main()
