import unittest
from bdsp_save_converter_evidence import absolute_offsets

class NativeOffsetsTests(unittest.TestCase):
    def test_absolute(self):
        self.assertEqual(absolute_offsets(588156,(316,348)),[588472,588504])
    def test_invalid(self):
        for rel in ((348,316),(316,349),(316,348,380),()):
            with self.assertRaises(ValueError):absolute_offsets(588156,rel)
        with self.assertRaises(ValueError):absolute_offsets(-1,(316,348))
        with self.assertRaises(ValueError):absolute_offsets(588156,(316,348),31)
if __name__=="__main__":unittest.main()
