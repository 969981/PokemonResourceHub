import unittest
from early_special_adapter import RECORD, decode, encode, rows

class TestEarlySpecial(unittest.TestCase):
    def test_pcny(self):
        raw = RECORD.pack(25, 50, 11, 85, 0, 0, 0)
        row = rows(raw, "pcny_gift")[0]
        self.assertEqual(row[:6], (None, None, 25, 0, 50, 50))
        self.assertEqual(row[-1]["distribution_name"], "Sixth")
        self.assertEqual(encode(decode(raw, "pcny_gift")), raw)
    def test_walker(self):
        raw = RECORD.pack(25, 10, 2, 85, 0, 0, 0) * 162
        data = rows(raw, "pokewalker")
        self.assertEqual(data[-1][:2], (26, 5))
        self.assertEqual(data[-1][-1]["course_name"], "AmityMeadow")
        self.assertEqual(data[-1][-1]["gender_raw"], 2)
        self.assertEqual(encode(decode(raw, "pokewalker")), raw)
    def test_invalid(self):
        for raw, kind in [(b"x", "pcny_gift"), (b"", "pcny_gift"), (RECORD.pack(25, 5, 12, 1, 0, 0, 0), "pcny_gift"), (RECORD.pack(25, 5, 0, 1, 0, 0, 0), "pokewalker")]:
            with self.subTest(kind=kind, size=len(raw)), self.assertRaises(ValueError):
                decode(raw, kind)
