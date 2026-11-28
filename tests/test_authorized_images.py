import struct
import unittest
from resourcehub.importers.authorized_images import sarc_members

class AuthorizedImageTests(unittest.TestCase):
    def test_sarc_bounds_and_member(self):
        name=b"a.bntx\0\0"
        payload=b"BNTXtest"
        start=20+12+16+8+len(name)
        data=(b"SARC"+struct.pack(">H",20)+b"\xfe\xff"+struct.pack(">IIHH",start+len(payload),start,0x100,0)
              +b"SFAT"+struct.pack(">HHI",12,1,0x65)
              +struct.pack(">IIII",1,0x01000000,0,len(payload))
              +b"SFNT"+struct.pack(">HH",8,0)+name+payload)
        self.assertEqual(list(sarc_members(data)),[("a.bntx",payload)])
        with self.assertRaises(ValueError):list(sarc_members(data[:-1]))
        with self.assertRaises(ValueError):list(sarc_members(b"not sarc"))
