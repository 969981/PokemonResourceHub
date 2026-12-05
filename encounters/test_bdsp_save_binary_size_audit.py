import struct
import unittest
from bdsp_save_binary_size_audit import decode_table
class BinarySizeTests(unittest.TestCase):
    def test_table(self):
        rows=decode_table(struct.pack("<16I",*([0xef0a4]*16)))
        self.assertEqual((rows[0]["version"],rows[-1]["version"]),(37,52))
        self.assertEqual(rows[-1]["length"],0xef0a4)
    def test_invalid(self):
        for b in (bytes(63),bytes(64)):
            with self.assertRaises(ValueError):decode_table(b)
