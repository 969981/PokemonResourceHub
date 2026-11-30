import json
from contextlib import closing
import sqlite3
import struct
import tempfile
import unittest
from pathlib import Path
from tools.import_audio_local import bank_media, metadata, scan

def chunk(tag, data):
    return tag + struct.pack("<I", len(data)) + data

class AudioTests(unittest.TestCase):
    def test_bank(self):
        data = chunk(b"BKHD", b"test") + chunk(b"DIDX", struct.pack("<III", 42, 1, 3)) + chunk(b"DATA", b"abcd")
        self.assertEqual(list(bank_media(data)), [(42, b"bcd")])

    def test_invalid_bank(self):
        with self.assertRaises(ValueError):
            list(bank_media(chunk(b"DIDX", struct.pack("<III", 1, 0, 9)) + chunk(b"DATA", b"x")))
        with self.assertRaises(ValueError):
            list(bank_media(b"DIDX" + struct.pack("<I", 100)))

    def test_metadata(self):
        result = metadata("sample rate: 48000 Hz\nchannels: 2\nloop start: 123 samples\nloop end: 456 samples")
        self.assertEqual(result["loop_start"], 123)
        self.assertEqual(result["loop_end"], 456)
        self.assertIsNone(result["samples"])

    def test_inventory(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            inp = root / "input"
            inp.mkdir()
            (inp / "123.wem").write_bytes(b"synthetic")
            (inp / "Stream.pck.7z.001").write_bytes(b"synthetic archive")
            (inp / "BGM.bnk").write_bytes(chunk(b"BKHD", struct.pack("<II", 145, 1)))
            out = root / "out"
            source = dict(game="TEST", version="0", repository="local", revision="fixture", path="sound")
            rows = scan(source, inp, out)
            self.assertEqual(len(rows), 3)
            self.assertEqual({r["status"] for r in rows}, {"inventoried", "external_unpack_required", "bank_indexed"})
            self.assertTrue(all(r["category"] == "unknown" for r in rows))
            with closing(sqlite3.connect(out / "audio_resources.sqlite")) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM audio_entry").fetchone()[0], 3)
            self.assertEqual(json.loads((out / "audio_manifest.json").read_text())["entries"], rows)
            with self.assertRaises(ValueError):
                scan(source, inp, inp / "out")
