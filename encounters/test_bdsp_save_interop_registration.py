import unittest
from bdsp_save_interop_registration import interop_row,scan_tables,targeted_rows

class Fake:
    def __init__(self,words):
        self.words=words;self.reloc={}
    def ptr(self,a):
        if a not in self.words:raise ValueError("unmapped")
        return self.words[a]
    u64=ptr
    def in_text(self,a):return 0x1000<=a<0x2000 and a%4==0
    def read(self,a,n):
        if n==56 and all(a+i*8 in self.words for i in range(7)):return bytes(n)
        if n==16 and a==0x7000:return bytes(n)
        raise ValueError("unmapped")

class InteropTests(unittest.TestCase):
    def test_shape_and_type(self):
        addr=0x8000;values=[0,0x1100,0x1200,0,0,0,0x5000]
        f=Fake({addr+8*i:v for i,v in enumerate(values)})
        self.assertEqual(interop_row(f,addr,{0x5000})["marshal_to_native"],0x1100)
        self.assertIsNone(interop_row(f,addr,{0x6000}))
        f.words[addr+8]=0x7000
        self.assertIsNone(interop_row(f,addr,{0x5000}))
    def test_relocation_target(self):
        addr=0x8000;values=[0,0x1100,0,0,0,0,0x5000]
        f=Fake({addr+8*i:v for i,v in enumerate(values)})
        f.reloc={addr+48:0x5000}
        rows=targeted_rows(f,{0x5000},{0x5000:[dict(name="SaveData")]})
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["neighbor_shape_matches"],[False]*4)
    def test_module_pair(self):
        addr=0x8000;anchor=0x9000
        f=Fake({addr+8*i:v for i,v in enumerate([0,0x1100,0,0,0,0,0x5000])}|{anchor-24:1,anchor-16:addr})
        f.reloc={anchor:0xa000}
        anchors,rows=scan_tables(f,0xa000,{0x5000},{0x5000:[dict(name="SaveData")]})
        self.assertEqual(anchors,[anchor])
        self.assertEqual(rows[0]["count"],1)
        self.assertEqual(len(rows[0]["selected"]),1)
if __name__=="__main__":unittest.main()
