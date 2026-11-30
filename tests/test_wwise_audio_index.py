import io
import struct
import tempfile
import unittest
from pathlib import Path
from tools.wwise_audio_index import pck_index, hirc_index
from tools.import_audio_local import scan

def chunk(tag, body):
    return tag + struct.pack("<I", len(body)) + body

def record(kind, oid, body):
    return struct.pack("<BII", kind, 4 + len(body), oid) + body

def package():
    # 28-byte fixed header, 4-byte language table, 4-byte bank table,
    # 24-byte stream table, 4-byte external table, 3-byte payload.
    header = b"AKPK" + struct.pack("<6I", 56, 1, 4, 4, 24, 4)
    tables = struct.pack("<III", 0, 0, 1) + struct.pack("<IIIII", 42, 1, 3, 64, 0) + struct.pack("<I", 0)
    return header + tables + b"wem"

class WwiseIndexTests(unittest.TestCase):
    def test_package(self):
        rows = pck_index(io.BytesIO(package()))
        self.assertEqual(rows, [dict(section="stream", media_id="42", language_id=0, offset=64, size=3, block_size=1)])

    def test_empty_package(self):
        data = struct.pack("<14I", 1263553345, 48, 1, 16, 4, 4, 4, 1, 12, 0, 7890547, 0, 0, 0)
        self.assertEqual(pck_index(io.BytesIO(data)), [])

    def test_truncated_package(self):
        with self.assertRaises(ValueError):
            pck_index(io.BytesIO(package()[:-1]))

    def test_hirc(self):
        data = chunk(b"BKHD", struct.pack("<II", 145, 100)) + chunk(b"HIRC", struct.pack("<I", 2) + record(4, 99, struct.pack("<BI", 1, 42)) + record(3, 42, b""))
        idx = hirc_index(data)
        self.assertEqual(idx["event_edges"], [dict(event_id=99, action_id=42, status="local_action")])
        self.assertEqual(idx["type_counts"], {"4": 1, "3": 1})
        with self.assertRaises(ValueError):
            hirc_index(data[:-1])

    def test_package_scan(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp = root / "input"
            inp.mkdir()
            (inp / "Stream.pck").write_bytes(package())
            rows = scan(dict(game="TEST", version="0", repository="local", revision="fixture", path="sound"), inp, root / "out")
            self.assertEqual([r["status"] for r in rows], ["package_indexed", "inventoried"])
            self.assertEqual(rows[1]["native_path"], "sound/Stream.pck")
            self.assertEqual(rows[1]["offset"], 64)
            self.assertEqual(len(rows[1]["media_sha256"]), 64)

    def test_direct_play_mapping(self):
        data = chunk(b"BKHD", struct.pack("<II", 145, 100)) + chunk(
            b"HIRC", struct.pack("<I", 5)
            + record(4, 99, struct.pack("<BII", 2, 42, 43))
            + record(3, 42, struct.pack("<HIB", 0x0403, 55, 0))
            + record(3, 43, struct.pack("<HIB", 0x0103, 55, 0))
            + record(2, 55, struct.pack("<IBIIB", 0x40001, 2, 1234, 20, 0))
            + record(3, 44, struct.pack("<HIB", 0x0403, 55, 1)))
        idx = hirc_index(data)
        self.assertEqual(len(idx["action_targets"]), 3)
        self.assertEqual(len(idx["sound_sources"]), 1)
        self.assertEqual(idx["direct_play_edges"], [dict(
            event_id=99, action_id=42, sound_id=55, media_id=1234,
            stream_type=2, status="direct_reference_media_presence_unverified")])
        self.assertEqual(idx["action_targets"][0]["target_type"], 2)

    def test_source_plugin_not_media(self):
        data = chunk(b"BKHD", struct.pack("<II", 145, 100)) + chunk(
            b"HIRC", struct.pack("<I", 1) +
            record(2, 55, struct.pack("<IBIIB", 0x40002, 2, 1234, 20, 0)))
        self.assertIsNone(hirc_index(data)["sound_sources"][0]["media_id"])

    def test_unknown_version_no_guess(self):
        data = chunk(b"BKHD", struct.pack("<II", 999, 100)) + chunk(
            b"HIRC", struct.pack("<I", 1) +
            record(2, 55, struct.pack("<IBIIB", 0x40001, 2, 1234, 20, 0)))
        self.assertEqual(hirc_index(data)["sound_sources"], [])
