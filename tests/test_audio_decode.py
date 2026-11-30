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

    def test_actual_opusnx(self):
        decoder = shutil.which("vgmstream-cli")
        if not decoder:
            if os.environ.get("REQUIRE_AUDIO_TOOLS"):
                self.fail("missing vgmstream")
            self.skipTest("missing vgmstream")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wav, ogg, wem = root/"tone.wav", root/"tone.ogg", root/"tone.wem"
            fixture(wav)
            subprocess.run([self.ffmpeg, "-v", "error", "-y", "-i", str(wav),
                            "-c:a", "libopus", "-frame_duration", "20", str(ogg)], check=True)
            # Reframe only our own generated Opus packets, not any game audio.
            data = ogg.read_bytes()
            pos, pending, packets = 0, bytearray(), []
            while pos < len(data):
                self.assertEqual(data[pos:pos+4], b"OggS")
                n = data[pos+26]
                lengths = data[pos+27:pos+27+n]
                p = pos+27+n
                for length in lengths:
                    pending.extend(data[p:p+length])
                    p += length
                    if length < 255:
                        packets.append(bytes(pending))
                        pending.clear()
                pos = p
            self.assertFalse(pending)
            self.assertTrue(packets[0].startswith(b"OpusHead"))
            self.assertTrue(packets[1].startswith(b"OpusTags"))
            payload = b"".join(struct.pack(">II", len(p), 0)+p for p in packets[2:])
            fmt = bytearray(40)
            struct.pack_into("<HHIIHHH", fmt, 0, 0x3039, 2, 48000, 192000, 4, 16, 22)
            struct.pack_into("<I", fmt, 24, 48000)
            struct.pack_into("<I", fmt, 32, len(payload))
            body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(payload)) + payload
            wem.write_bytes(b"RIFF" + struct.pack("<I",len(body)) + body)
            for output_format in ("flac", "opus"):
                row = dict(media_sha256=hashlib.sha256(wem.read_bytes()).hexdigest())
                decode(wem, row, root, decoder, self.ffmpeg, output_format, self.ffprobe)
                self.assertEqual(row["status"], "decoded", row.get("error"))
                self.assertEqual(row["pcm_validation"]["output_pcm"]["samples"],48000)

    def test_actual_loop_flac_tags(self):
        decoder = shutil.which("vgmstream-cli")
        if not decoder:
            if os.environ.get("REQUIRE_AUDIO_TOOLS"):
                self.fail("missing vgmstream")
            self.skipTest("missing vgmstream")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wem = root/"loop.wem"
            fixture(wem)
            original = wem.read_bytes()
            # RIFF smpl loop end is inclusive. Native decoder reports exclusive end.
            smpl = struct.pack("<9I", 0,0,20833,60,0,0,0,1,0)
            smpl += struct.pack("<6I", 0,0,1200,23999,0,0)
            body = original[8:] + b"smpl" + struct.pack("<I",len(smpl)) + smpl
            wem.write_bytes(b"RIFF"+struct.pack("<I",len(body))+body)
            row = dict(media_sha256=hashlib.sha256(wem.read_bytes()).hexdigest())
            decode(wem,row,root,decoder,self.ffmpeg,"flac",self.ffprobe)
            self.assertEqual(row["status"],"decoded",row.get("error"))
            self.assertEqual(row["loop_evidence"]["start"],1200)
            self.assertEqual(row["loop_evidence"]["end"],24000)
            self.assertEqual(row["loop_evidence"]["tags"],
                             {"LOOPSTART":"1200","LOOPEND":"24000","LOOPLENGTH":"22800"})
            self.assertEqual(row["pcm_validation"]["status"],"pcm_exact")

    def test_actual_conversion_cache(self):
        from tools.audio_conversion_cache import fingerprint, reuse, store
        decoder = shutil.which("vgmstream-cli")
        if not decoder:
            if os.environ.get("REQUIRE_AUDIO_TOOLS"):
                self.fail("missing vgmstream")
            self.skipTest("missing vgmstream")
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            wem=root/"tone.wem"
            fixture(wem)
            sig=fingerprint(decoder,self.ffmpeg,self.ffprobe)
            digest=hashlib.sha256(wem.read_bytes()).hexdigest()
            row=dict(media_sha256=digest)
            decode(wem,row,root,decoder,self.ffmpeg,"flac",self.ffprobe)
            self.assertEqual(row["status"],"decoded",row.get("error"))
            store(root,row,"flac",sig)
            fresh=dict(media_sha256=digest)
            self.assertTrue(reuse(root,fresh,"flac",sig,self.ffmpeg,self.ffprobe))
            self.assertEqual(fresh["conversion_cache"],"verified_hit")
            self.assertFalse(reuse(root,dict(media_sha256=digest),"opus",sig,self.ffmpeg,self.ffprobe))
            self.assertFalse(reuse(root,dict(media_sha256=digest),"flac","changed",self.ffmpeg,self.ffprobe))
            path=root/row["output"]
            with path.open("ab") as f:
                f.write(b"corrupt")
            self.assertFalse(reuse(root,dict(media_sha256=digest),"flac",sig,self.ffmpeg,self.ffprobe))
