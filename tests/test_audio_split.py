import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools.audio_split_archive import split_groups, validate_parts, parse_listing, recover
from tools.import_audio_local import scan

def empty_package():
    return struct.pack("<14I", 1263553345, 48, 1, 16, 4, 4, 4, 1, 12, 0, 7890547, 0, 0, 0)

class SplitTests(unittest.TestCase):
    def test_group_validation(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            a = root / "Stream.pck.7z.001"
            b = root / "Stream.pck.7z.002"
            a.write_bytes(b"1234")
            b.write_bytes(b"12")
            group = split_groups([b, a])[root / "Stream.pck"]
            validate_parts(group)
            self.assertEqual([i for i, _ in group], [1, 2])
            with self.assertRaises(ValueError):
                validate_parts(group[1:])

    def test_listing(self):
        self.assertEqual(parse_listing("Path = dir/Stream.pck\nSize = 56\n", "Stream.pck"),
                         ("dir/Stream.pck", 56))
        for name in ("../Stream.pck", "/Stream.pck", "C:/Stream.pck", "Other.pck"):
            with self.assertRaises(ValueError):
                parse_listing(f"Path = {name}\nSize = 56\n", "Stream.pck")
        with self.assertRaises(ValueError):
            parse_listing("Path = Stream.pck\nSize = 56\n\nPath = Stream.pck\nSize = 56", "Stream.pck")

    def test_scan_lineage(self):
        def fake(parts, expected, target, executable):
            target.write_bytes(empty_package())
            return {"member": expected, "size": 56}
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp = root / "input"
            inp.mkdir()
            (inp / "Stream.pck.7z.001").write_bytes(b"fixture")
            source = dict(game="TEST", version="0", repository="local", revision="fixture", path="sound")
            with patch("tools.import_audio_local.recover", fake):
                rows = scan(source, inp, root / "out", unpack=True)
            self.assertEqual([r["status"] for r in rows], ["archive_part_indexed", "archive_restored", "package_indexed"])
            self.assertEqual(rows[-1]["archive_parts"][0]["native_path"], "sound/Stream.pck.7z.001")
            self.assertEqual(rows[-1]["entry_count"], 0)

    @unittest.skipUnless(shutil.which("7z") or shutil.which("7zz"), "7-Zip unavailable")
    def test_real_7zip_split(self):
        sevenzip = shutil.which("7z") or shutil.which("7zz")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "Stream.pck"
            source.write_bytes(empty_package())
            subprocess.run([sevenzip, "a", "-t7z", "-v64b", "Stream.pck.7z", source.name],
                           cwd=root, capture_output=True, check=True)
            parts = split_groups(root.iterdir())[source]
            self.assertGreater(len(parts), 1)
            dest = root / "recovered.pck"
            recover(parts, source.name, dest, sevenzip)
            self.assertEqual(dest.read_bytes(), source.read_bytes())
