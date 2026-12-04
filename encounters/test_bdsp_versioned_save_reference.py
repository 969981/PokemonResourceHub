import hashlib
import struct
import unittest
from bdsp_versioned_save_reference import LENGTHS,size_for_version,verify_versioned,HASH_OFFSET,HASH_LENGTH
class VersionedSaveTests(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual([size_for_version(v) for v in range(37,53)],list(LENGTHS))
        for v in (36,53,-1,True,0xffffffff):
            with self.assertRaises(ValueError):size_for_version(v)
    def test_all_synthetic_versions(self):
        for v in range(37,53):
            data=bytearray(size_for_version(v))
            struct.pack_into("<I",data,0,v)
            data[4]=v
            data[HASH_OFFSET:HASH_OFFSET+HASH_LENGTH]=hashlib.md5(data,usedforsecurity=False).digest()
            before=bytes(data)
            self.assertTrue(verify_versioned(data))
            self.assertEqual(bytes(data),before)
            data[4]^=1
            self.assertFalse(verify_versioned(data))
            with self.assertRaises(ValueError):verify_versioned(data[:-1])
            with self.assertRaises(ValueError):verify_versioned(data+b"\0")
