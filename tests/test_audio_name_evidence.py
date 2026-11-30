import io
import struct
import unittest
from tools.audio_name_evidence import wwise_id, event_name_candidates, wem_header

class NameEvidenceTests(unittest.TestCase):
    def test_original_hashes(self):
        self.assertEqual(wwise_id("BGM"), 412724365)
        self.assertEqual(wwise_id("BGM_Common"), 1373894107)
        self.assertEqual(wwise_id("Entry Cue"), 43573010)
        self.assertEqual(wwise_id("Exit Cue"), 1539036744)
        self.assertEqual(wwise_id("PLAY_BGM_VS_TRAINER_01"), 3496781074)

    def test_names(self):
        rows = event_name_candidates(b"\0PLAY_BGM_VS_TRAINER_01\0STOP_UNKNOWN\0", {3496781074})
        self.assertEqual([r["status"] for r in rows], ["hash_matches_event", "unmatched"])
        self.assertEqual(rows[0]["byte_offset"], 1)

    def test_wem_odd_final(self):
        fmt = struct.pack("<HHIIHH", 0x3039, 2, 48000, 192000, 4, 16)
        body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", 3) + b"abc"
        data = b"RIFF" + struct.pack("<I", len(body)) + body
        self.assertEqual(wem_header(io.BytesIO(data))["format_code"], 0x3039)
        with self.assertRaises(ValueError):
            wem_header(io.BytesIO(data[:-1]))
