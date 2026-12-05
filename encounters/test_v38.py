import struct
import unittest
from bdsp_underground_native import Reader
from bdsp_gamesettings_native import decode_object,compile_tree

def node(level,t,name,size=-1,flags=0):
    return dict(level=level,type=t,name=name,size=size,flags=flags)

class TestGamesettingsNative(unittest.TestCase):
    def test_nested_array_alignment(self):
        tree=[node(0,"Root","Base"),node(1,"vector","rows"),node(2,"Array","Array"),
              node(3,"int","size",4),node(3,"Row","data"),
              node(4,"common_907","species",2),node(4,"UInt8","level",1,0x4000),
              node(4,"int","zone",4),node(1,"int","tail",4)]
        raw=struct.pack("<iHBxiHBxii",2,25,5,343,26,6,344,9)
        v=decode_object(Reader(raw),tree)
        self.assertEqual(v,{"rows":[{"species":25,"level":5,"zone":343},{"species":26,"level":6,"zone":344}],"tail":9})
        with self.assertRaises(ValueError):
            decode_object(Reader(raw+b"x"),tree)
    def test_string_and_pointer(self):
        tree=[node(0,"Root","Base"),node(1,"string","name"),node(1,"PPtr<Object>","ptr",12),
              node(2,"int","m_FileID",4),node(2,"SInt64","m_PathID",8)]
        raw=struct.pack("<i4siq",3,b"abc\0",0,-123)
        self.assertEqual(decode_object(Reader(raw),tree),{"name":"abc","ptr":{"m_FileID":0,"m_PathID":-123}})
    def test_unsupported_leaf(self):
        with self.assertRaises(ValueError):
            decode_object(Reader(b"1234"),[node(0,"Unknown","Base",4)])
    def test_bad_depth(self):
        with self.assertRaises(ValueError):
            compile_tree([node(0,"Root","Base"),node(2,"int","x",4)])
