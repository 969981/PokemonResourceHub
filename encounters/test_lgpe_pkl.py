import unittest
import struct
import lgpe_pkl as codec

class TestCodec(unittest.TestCase):
    def setUp(self):
        self.raw = b"gg" + struct.pack("<HIII", 2, 16, 24, 32) + bytes([3,0,28,0,25,1,3,4,4,0,0,0,16,0,5,8])

    def test_roundtrip(self):
        doc = codec.decode(self.raw)
        self.assertEqual(doc["areas"][0]["slots"][0]["species"], 25)
        self.assertEqual(doc["areas"][0]["slots"][0]["crossover_flags"], 1)
        self.assertEqual(codec.encode(doc), self.raw)

    def test_bad_magic(self):
        with self.assertRaises(ValueError):
            codec.decode(b"xx" + self.raw[2:])

    def test_bad_offsets(self):
        with self.assertRaises(ValueError):
            codec.decode(self.raw[:8] + struct.pack("<I", 17) + self.raw[12:])

    def test_truncated(self):
        with self.assertRaises(ValueError):
            codec.decode(self.raw[:-1])

    def test_overflow(self):
        doc = codec.decode(self.raw)
        doc["areas"][0]["slots"][0]["species"] = 256
        with self.assertRaises(ValueError):
            codec.encode(doc)

if __name__ == "__main__":
    unittest.main()
