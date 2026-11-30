import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from tools.convert_bgm_allowlist import git_blob_sha1, convert_allowlist, summarize
from tools.import_audio_local import loop_evidence

class AllowlistTests(unittest.TestCase):
    def test_preflight_and_selected_only(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp = root / "in"
            inp.mkdir()
            src = inp / "123.wem"
            with wave.open(str(src), "wb") as f:
                f.setparams((1,2,48000,0,"NONE","not compressed"))
                f.writeframes(b"\x00\x00" * 48)
            (inp / "456.wem").write_bytes(b"not selected")
            registry = dict(game="TEST", version="1", repository="local", revision="r",
                            entries=[dict(media_id="123", path="123.wem", size=src.stat().st_size,
                                          git_blob=git_blob_sha1(src))])
            out = root / "out"
            report = convert_allowlist(registry, inp, out)
            self.assertEqual(report["status"], "source_verified")
            self.assertEqual(len(report["entries"]), 1)
            self.assertEqual(report["entries"][0]["wem_header"]["sample_rate"], 48000)
            def fake(path,row,*args):
                row["status"] = "decoded"
            with patch("tools.convert_bgm_allowlist.decode", side_effect=fake) as run:
                report = convert_allowlist(registry, inp, out, convert=True)
                self.assertEqual(report["status"], "decoded")
                self.assertEqual(run.call_count, 1)
            src.write_bytes(b"changed")
            with patch("tools.convert_bgm_allowlist.decode") as run:
                report = convert_allowlist(registry, inp, out, convert=True)
                self.assertEqual(report["status"], "preflight_failed")
                run.assert_not_called()
            self.assertEqual(json.loads((out/"bgm_conversion.json").read_text()), report)

    def test_loop_evidence(self):
        pcm = dict(samples=48000,sample_rate=48000)
        self.assertEqual(loop_evidence({},pcm)["status"], "not_reported")
        self.assertEqual(loop_evidence(dict(loop_start=100,loop_end=48000),pcm)["end"], 48000)
        with self.assertRaises(ValueError):
            loop_evidence(dict(loop_start=100,loop_end=48001),pcm)
        with self.assertRaises(ValueError):
            loop_evidence(dict(loop_start=100),pcm)

    def test_summary_distinguishes_hashes_and_loops(self):
        row = dict(status="decoded", output_sha256="same",
                   loop_evidence=dict(status="bounds_valid",preservation="manifest_and_verified_flac_tags"),
                   pcm_validation=dict(status="pcm_exact",output_pcm=dict(samples=48000,sample_rate=48000)))
        result=summarize([row,row,dict(status="decode_failed")])
        self.assertEqual(result["decoded"],2)
        self.assertEqual(result["unique_output_hashes"],1)
        self.assertEqual(result["loop_tags_verified"],2)
        self.assertEqual(result["total_decoded_seconds"],2)
