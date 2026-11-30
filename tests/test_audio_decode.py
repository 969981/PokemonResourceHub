import hashlib
import math
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from tools.audio_pcm_validation import verify_transcode
from tools.import_audio_local import decode

def fixture(path):
    data = b"".join(struct.pack("<hh", int(12000*math.sin(i*2*math.pi*440/48000)),
                                int(8000*math.sin(i*2*math.pi*660/48000))) for i in range(48000))
    with wave.open(str(path), "wb") as f:
        f.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
        f.writeframes(data)

class DecodeTests(unittest.TestCase):
    def setUp(self):
        self.ffmpeg = shutil.which("ffmpeg")
        self.ffprobe = shutil.which("ffprobe")
        if not self.ffmpeg or not self.ffprobe:
            if os.environ.get("REQUIRE_AUDIO_TOOLS"):
                self.fail("missing FFmpeg/FFprobe")
            self.skipTest("missing FFmpeg/FFprobe")

    def test_actual_ffmpeg(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wav = root / "tone.wav"
            fixture(wav)
            for fmt, codec in [("flac", "flac"), ("opus", "libopus")]:
                out = root / ("tone." + fmt)
                subprocess.run([self.ffmpeg, "-v", "error", "-y", "-i", str(wav),
                                "-c:a", codec, str(out)], check=True)
                result = verify_transcode(wav, out, fmt, self.ffmpeg, self.ffprobe)
                self.assertEqual(result["output_pcm"]["samples"], 48000)
                self.assertEqual(result["status"], "pcm_exact" if fmt == "flac" else
                                 "lossy_duration_channels_verified")
            with self.assertRaises(ValueError):
                verify_transcode(wav, root / "tone.opus", "flac", self.ffmpeg, self.ffprobe)

    def test_actual_vgmstream(self):
        decoder = shutil.which("vgmstream-cli")
        if not decoder:
            if os.environ.get("REQUIRE_AUDIO_TOOLS"):
                self.fail("missing vgmstream")
            self.skipTest("missing vgmstream")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wem = root / "tone.wem"
            fixture(wem)
            for fmt in ("wav", "flac", "opus"):
                row = dict(media_sha256=hashlib.sha256(wem.read_bytes()).hexdigest())
                decode(wem, row, root, decoder, self.ffmpeg, fmt, self.ffprobe)
                self.assertEqual(row["status"], "decoded", row.get("error"))
                self.assertEqual(row["pcm_validation"]["output_pcm"]["samples"], 48000)
