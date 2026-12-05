import struct
import unittest
from bdsp_unity_locator import EXPECTED, lz4, locate, unpack

class TestBDSPUnityLocator(unittest.TestCase):
    def test_lz4_overlapping(self):
        self.assertEqual(lz4(bytes([0x13,65,1,0]),8),b"A"*8)
        self.assertEqual(lz4(bytes([0x30])+b"abc",3),b"abc")
    def test_lz4_invalid(self):
        for data,size in [(b"\x10",1),(b"\x00\0\0",4),(b"\x20ab",1),(b"\x10a",2)]:
            with self.subTest(data=data),self.assertRaises(ValueError):
                lz4(data,size)
    def test_exact_length_prefixed_path(self):
        path=b"assets/ugassets/datatable/ug_encounttable/ugencount_04.asset"
        data=struct.pack("<I",len(path))+path+b"w\0"
        self.assertEqual(locate(data),[dict(offset=4,path=path.decode())])
        self.assertEqual(locate(b"xxxx"+path),[])
        self.assertEqual(len(EXPECTED),17)
    def test_bundle(self):
        payload=b"abc"
        info=b"\0"*16+struct.pack(">I IIH I QQI",1,3,3,0,1,0,3,4)+b"CAB-test\0"
        # single literal-only LZ4 block-info stream
        n=len(info)
        packed=bytes([0xf0,n-15])+info
        pre=b"UnityFS\0"+struct.pack(">I",7)+b"5.x.x\0"+"2019.4.27f1".encode()+b"\0"
        hlen=(len(pre)+20+15)&~15
        raw=pre+struct.pack(">QIII",hlen+len(packed)+len(payload),len(packed),len(info),67)
        raw+=b"\0"*(hlen-len(raw))+packed+payload
        header,decoded=unpack(raw)
        self.assertEqual(decoded,payload)
        self.assertEqual(header["nodes"][0]["name"],"CAB-test")
        with self.assertRaises(ValueError):
            unpack(raw[:-1])
