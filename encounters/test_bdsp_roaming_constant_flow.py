import unittest
from bdsp_roaming_constant_flow import merge,reg

class ConstantFlowTests(unittest.TestCase):
    def test_merge_drops_unknown(self):
        self.assertEqual(merge({"x0":frozenset([481]),"x1":frozenset([50])},{"x0":frozenset([488])}),{"x0":frozenset([481,488])})
    def test_merge_limit(self):
        self.assertEqual(merge({"x0":frozenset(range(8))},{"x0":frozenset([8])}),{})
    def test_register_alias(self):
        self.assertEqual(reg("w19"),"x19")
if __name__=="__main__":
    unittest.main()
