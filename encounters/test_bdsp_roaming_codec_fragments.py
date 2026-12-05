import unittest
from bdsp_roaming_codec_fragments import checksum,crypt,host_copy
from bdsp_native_rng_replay import OBJ
class CodecFragmentTests(unittest.TestCase):
    def test_checksum(self):
        self.assertEqual(checksum(bytes.fromhex("ffff0200")),1)
        with self.assertRaises(ValueError):checksum(b"x")
    def test_crypt(self):
        self.assertEqual(crypt(b"\0\0",0),b"\0\0")
        for s in (0,1,0xffffffff):
            b=bytes(range(32))
            self.assertEqual(crypt(crypt(b,s),s),b)
    def test_host_copy(self):
        b=bytes(range(16))
        self.assertEqual(host_copy(b,dict(x0=OBJ+8,x1=OBJ,x2=4)),b[:8]+b[:4]+b[12:])
        with self.assertRaises(ValueError):host_copy(b,dict(x0=OBJ+1,x1=OBJ,x2=4))
if __name__=="__main__":unittest.main()
