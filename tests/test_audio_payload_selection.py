import io
import os
import shutil
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from tools.audio_media_evidence import audit_evidence
from tools.audio_payload_selection import process, select


def fixture(sample=0):
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        w.writeframes(struct.pack("<h", sample) * 480)
    return f.getvalue()


def chunk(tag, data):
    return tag + struct.pack("<I", len(data)) + data


def bank(entries):
    idx, data = bytearray(), bytearray()
    for mid, payload in entries.items():
        idx.extend(struct.pack("<III", mid, len(data), len(payload)))
        data.extend(payload)
    return chunk(b"DIDX", idx) + chunk(b"DATA", data)


def row(mid, mode, candidates=()):
    return dict(media_id=str(mid), stream_types=[mode], candidates=list(candidates))


def entry(name, payload, offset=0):
    return dict(package=name, offset=offset, size=len(payload), language_id=0)


class PayloadSelectionTests(unittest.TestCase):
    def test_mode_selection_and_prefix(self):
        full = fixture()
        frag = full[:-32]
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            path = out/"stream.pck"
            path.write_bytes(full)
            paths = {"stream": path}
            bank_data = bank({1: full, 2: frag, 3: frag[:-1]+b"x"})
            rows = [row(1, 0), row(2, 1, [entry("stream", full)]),
                    row(3, 1, [entry("stream", full)]),
                    row(4, 2, [entry("stream", full)]),
                    row(5, 0, [entry("stream", full)])]
            audit_evidence(bank_data, rows, paths)
            summary = process(rows, 145, bank_data, paths, out)
            self.assertEqual([r["status"] for r in rows], [
                "container_verified", "container_verified", "unresolved_payload",
                "container_verified", "unresolved_payload"])
            self.assertEqual(rows[1]["selection_reason"], "prefetch_exact_prefix_verified")
            self.assertEqual(rows[2]["selection_reason"], "prefetch_prefix_mismatch")
            self.assertEqual(summary["unique_decoded_hashes"], 0)
            self.assertIsNone(select(rows[0], 88)[0])

    def test_identical_and_conflicting_streams(self):
        a, b = fixture(), fixture(1)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            paths = {n: out/n for n in ("a", "b", "c")}
            for n, payload in (("a", a), ("b", a), ("c", b)):
                paths[n].write_bytes(payload)
            rows = [row(1, 2, [entry("b", a), entry("a", a)]),
                    row(2, 2, [entry("a", a), entry("c", b)]),
                    row(3, 2, [entry("a", a)])]
            rows[2]["stream_types"] = [0, 2]
            data = bank({})
            audit_evidence(data, rows, paths)
            process(rows, 128, data, paths, out)
            self.assertEqual(rows[0]["selected_payload"]["package"], "a")
            self.assertEqual(rows[0]["selection_reason"], "identical_bytes")
            self.assertEqual(rows[1]["selection_reason"], "distinct_full_riff_candidates")
            self.assertEqual(rows[2]["selection_reason"], "unsupported_or_mixed_stream_modes")

    def test_real_decode_and_reuse(self):
        missing = [n for n in ("vgmstream-cli", "ffmpeg", "ffprobe") if not shutil.which(n)]
        if missing:
            if os.getenv("REQUIRE_AUDIO_TOOLS") == "1":
                self.fail("missing tools: "+str(missing))
            self.skipTest("missing tools: "+str(missing))
        full = fixture()
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            path = out/"source.pck"
            path.write_bytes(full)
            paths = {"stream": path}
            data = bank({1: full})
            def fresh():
                rows = [row(1, 0), row(2, 2, [entry("stream", full)])]
                audit_evidence(data, rows, paths)
                return rows
            rows = fresh()
            summary = process(rows, 135, data, paths, out, True, "flac", True)
            self.assertEqual([r["status"] for r in rows], ["decoded", "decoded"])
            self.assertEqual(summary["unique_decoded_hashes"], 1)
            self.assertEqual(summary["same_run_reuse"], 1)
            self.assertEqual(rows[0]["output"], rows[1]["output"])
            again = fresh()
            summary = process(again, 135, data, paths, out, True, "flac", True)
            self.assertEqual(summary["persistent_reuse"], 1)
            self.assertEqual(summary["same_run_reuse"], 1)
            (out/again[0]["output"]).write_bytes(b"corrupted")
            final = fresh()
            summary = process(final, 135, data, paths, out, True, "flac", True)
            self.assertEqual(summary["persistent_reuse"], 0)
            self.assertEqual([r["status"] for r in final], ["decoded", "decoded"])
