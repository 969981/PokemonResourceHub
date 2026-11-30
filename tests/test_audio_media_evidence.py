import io
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from tools.audio_media_evidence import Slice, classify, identity, audit_evidence


def fixture(sample=0):
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        w.writeframes(struct.pack("<h", sample) * 48)
    return f.getvalue()


def chunk(tag, data):
    return tag + struct.pack("<I", len(data)) + data


class MediaEvidenceTests(unittest.TestCase):
    def test_complete_and_truncated(self):
        data = fixture()
        good = classify(io.BytesIO(data))
        fragment = classify(io.BytesIO(data[:-8]))
        self.assertEqual(good["completeness"], "full_riff_candidate")
        self.assertEqual(fragment["completeness"], "truncated_riff_prefetch_possible")
        self.assertEqual(identity([good, fragment]), "incomplete_or_unverified_candidates")
        self.assertEqual(classify(io.BytesIO(data+b"x"))["completeness"], "unsupported_or_invalid")

    def test_identity(self):
        a, b = [classify(io.BytesIO(fixture(i))) for i in (0, 1)]
        self.assertEqual(identity([]), "missing")
        self.assertEqual(identity([a]), "unique_full_riff_candidate")
        self.assertEqual(identity([a, a]), "identical_full_riff_candidates")
        self.assertEqual(identity([a, b]), "distinct_full_riff_candidates")

    def test_bounded_slice(self):
        data = fixture()
        self.assertEqual(classify(Slice(io.BytesIO(b"prefix"+data+b"suffix"), 6, len(data))),
                         classify(io.BytesIO(data)))
        with self.assertRaises(ValueError):
            Slice(io.BytesIO(data), 1, len(data))

    def test_bank_and_cross_package_associations(self):
        data = fixture()
        bank = chunk(b"DIDX", struct.pack("<III", 1, 0, len(data))) + chunk(b"DATA", data)
        with tempfile.TemporaryDirectory() as td:
            paths = {name: Path(td)/name for name in ("a.pck", "b.pck")}
            for p in paths.values():
                p.write_bytes(data)
            def e(name):
                return dict(package=name, offset=0, size=len(data), language_id=0)
            rows = [dict(media_id="1", candidates=[e("a.pck"), e("b.pck")]),
                    dict(media_id="2", candidates=[e("b.pck")])]
            result = audit_evidence(bank, rows, paths)
            self.assertEqual(rows[0]["payload_identity"], "identical_full_riff_candidates")
            self.assertEqual(rows[0]["payload_evidence"][0]["origin"], "bank_didx_data")
            self.assertEqual(result["full_riff_candidate_count"], 4)
            self.assertEqual(result["unique_full_riff_hashes"], 1)
            self.assertEqual(len(result["identical_hash_groups"][0]["associations"]), 4)
