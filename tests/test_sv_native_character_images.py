import struct
import unittest
from resourcehub.importers.sv_native_character_images import category,layout_sections,identity_source

class NativeCharacterTests(unittest.TestCase):
    def test_namespace(self):
        self.assertEqual(category("appli/tex/chara_s/a/a.bntx"),"character_small")
        self.assertEqual(category("appli/tex/pokedex_capture_thum_dlc2/a/a.bntx"),"pokedex_thumbnail_dlc2")
        self.assertIsNone(category("appli/data/chara/a.bntx"))
        self.assertEqual(identity_source("world/data/trainer/trdata/trdata_array.bin"),"native_table_candidate")
    def test_layout_bounds(self):
        data=b"FLYT"+b"\xff\xfe"+struct.pack("<H",20)+bytes.fromhex("00000009")+struct.pack("<IHH",28,1,0)+b"txl1"+struct.pack("<I",8)
        self.assertEqual(layout_sections(data)["sections"][0]["tag"],"txl1")
        with self.assertRaises(ValueError):layout_sections(data[:-1])
