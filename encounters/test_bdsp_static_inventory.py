import struct
import unittest
from bdsp_static_inventory import metadata_inventory, token_hits, categories

class StaticInventoryTests(unittest.TestCase):
    def test_metadata_bounds_and_exact_offsets(self):
        strings=b"Other\0GetMvPoke\0LegendPoke\0FixedEncount\0"
        raw=struct.pack("<8I",0xFAB11BAF,27,0,0,0,0,32,len(strings))+strings
        result=metadata_inventory(raw)
        self.assertEqual([x["identifier"] for x in result["identifiers"]],["GetMvPoke","LegendPoke","FixedEncount"])
        self.assertEqual(result["identifiers"][0]["offset"],38)
        self.assertEqual(result["identifiers"][0]["string_index"],6)
        with self.assertRaises(ValueError):
            metadata_inventory(raw[:-1])
    def test_tokens_and_scope(self):
        rows=list(token_hits(b"\x00ev_mvpoke_start\x00other\x00legendpoke",100))
        self.assertEqual(rows[0]["offset"],101)
        self.assertEqual(rows[0]["categories"],["roaming"])
        self.assertEqual(rows[1]["categories"],["legendary"])
        self.assertEqual(categories("Other"),[])

if __name__=="__main__":
    unittest.main()
