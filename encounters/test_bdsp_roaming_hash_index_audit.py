import hashlib
import unittest
from bdsp_roaming_hash_index_audit import HASH_OFFSET,HASH_LENGTH,verify_reference
class HashReferenceTests(unittest.TestCase):
    def test_synthetic_read_only(self):
        size=HASH_OFFSET+HASH_LENGTH+32
        data=bytearray(size+16)
        data[4]=17
        digest=hashlib.md5(data[:size],usedforsecurity=False).digest()
        data[HASH_OFFSET:HASH_OFFSET+16]=digest
        original=bytes(data)
        self.assertTrue(verify_reference(data,size))
        self.assertEqual(bytes(data),original)
        data[-1]=1
        self.assertTrue(verify_reference(data,size))
        data[4]^=1
        self.assertFalse(verify_reference(data,size))
    def test_range(self):
        for n in (0,-1,True,HASH_OFFSET+15,HASH_OFFSET+17):
            with self.assertRaises(ValueError):verify_reference(bytes(HASH_OFFSET+16),n)
