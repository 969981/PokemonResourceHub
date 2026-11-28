import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from resourcehub.importers.pkhex import read_enum, sprite_candidate, png_size, classify, read_text_table
from resourcehub.mapping.pkhex_sprite import sprite_key, candidate_keys

class PKHeXTests(unittest.TestCase):
    def test_enum(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/"enum.cs"
            p.write_text("public enum E : byte { None, A=3, B, MAX_COUNT, }")
            self.assertEqual(read_enum(p,"E"),{0:"None",3:"A",4:"B"})
    def test_sprite(self):
        self.assertEqual(sprite_key(25,8),"b_25_8p")
        self.assertEqual(sprite_key(25,3,context="Gen6"),"b_25_3c")
        self.assertEqual(sprite_key(449,gender=1,shiny=True),"b_449fs")
        self.assertEqual(sprite_key(869,form_argument=3),"b_869_0_3")
        self.assertEqual(sprite_key(716,context="Gen9a"),"b_716_1")
        self.assertEqual(sprite_key(386,context="Gen3",version="LG"),"b_386_2")
        self.assertEqual(sprite_key(493,10,context="Gen4"),"b_493_9")
        self.assertEqual(sprite_key(892,1),"b_892")
        self.assertEqual(candidate_keys(6,1,style="a",shiny=True),
                         ["a_6_1s","b_6_1s","a_6_1","b_6_1","a_6","b_unknown"])
    def test_candidate(self):
        self.assertEqual(sprite_candidate("b_869_0_3s"),(869,0,"default",1,3,"b","","inferred"))
        self.assertIsNone(sprite_candidate("b_99_gmaxs"))
        self.assertEqual(classify("PKHeX.Drawing.Misc/Resources/img/ribbons/ribbonmarkalpha.png"),"mark")
        self.assertEqual(png_size(b"bad"),(None,None))

    def test_localization_bom(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/"names.txt"
            for encoding in ("utf-8", "utf-8-sig", "utf-16", "utf-32"):
                p.write_bytes("蛋\n皮卡丘\n".encode(encoding))
                self.assertEqual(read_text_table(p).splitlines(), ["蛋","皮卡丘"])
            p.write_bytes(b"\x80")
            with self.assertRaisesRegex(ValueError, "names.txt"):
                read_text_table(p)
