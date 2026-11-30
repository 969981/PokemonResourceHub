import shutil
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from tools.audio_mix_export import export, wav_loop, append_wav_loop

def fixture(root,loop=True):
    source=root/"input.wav"
    with wave.open(str(source),"wb") as w:
        w.setparams((2,2,48000,0,"NONE","not compressed"))
        w.writeframes(struct.pack("<"+"h"*12,*[100,-100,200,-200,300,-300,400,-400,500,-500,600,-600]))
    spec=dict(rate=48000,channels=2,frames=8,sources={"a":str(source)},
              clips=[dict(source="a",source_start=0,at=1,frames=6)])
    if loop:
        spec["loop_frames"]=[2,8]
    return spec

class MixExportTests(unittest.TestCase):
    def test_sampler_loop_end_inclusive_and_riff_size(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            spec=fixture(root)
            source=Path(spec["sources"]["a"])
            original=source.read_bytes()
            append_wav_loop(source,[1,6])
            data=source.read_bytes()
            self.assertEqual(wav_loop(source),[1,6])
            self.assertEqual(struct.unpack_from("<I",data,4)[0],len(data)-8)
            self.assertEqual(data[-68:-64],b"smpl")
            self.assertEqual(struct.unpack("<15I",data[-60:])[12],5)
            self.assertEqual(data[8:len(original)],original[8:])
            with self.assertRaises(ValueError):
                append_wav_loop(source,[1,6])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"requires ffmpeg/ffprobe")
    def test_wav_and_flac_lossless_loop_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); spec=fixture(root)
            a=export(spec,root/"out.wav",block_frames=2)
            b=export(spec,root/"out.flac",block_frames=3)
            self.assertEqual(a["pcm_validation"]["status"],"pcm_exact")
            self.assertEqual(b["pcm_validation"]["status"],"pcm_exact")
            self.assertEqual(a["pcm_validation"]["output_pcm"]["pcm_s16le_sha256"],
                             b["pcm_validation"]["output_pcm"]["pcm_s16le_sha256"])
            self.assertEqual(wav_loop(root/"out.wav"),[2,8])
            self.assertEqual(b["loop_tags"],dict(LOOPSTART="2",LOOPEND="8",LOOPLENGTH="6"))
            self.assertEqual(a["pcm_validation"]["output_pcm"]["samples"],8)
            self.assertTrue(a["loop_metadata_embedded"])
            self.assertTrue(b["loop_metadata_embedded"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"requires ffmpeg/ffprobe")
    def test_no_loop_export(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); spec=fixture(root,False)
            for ext in ("wav","flac"):
                r=export(spec,root/("out."+ext))
                self.assertFalse(r["loop_metadata_embedded"])
                self.assertIsNone(r["loop_tags"])
            self.assertIsNone(wav_loop(root/"out.wav"))

    def test_invalid_loop_and_output_protection(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); spec=fixture(root)
            source=Path(spec["sources"]["a"])
            with self.assertRaises(ValueError):
                append_wav_loop(source,[2,7])
            with self.assertRaises(ValueError):
                export(spec,source)
            spec["loop_frames"]=[1,9]
            with self.assertRaises(ValueError):
                export(spec,root/"invalid.wav")
            self.assertFalse((root/"invalid.wav").exists())
            bad=root/"bad.wav"
            bad.write_bytes(source.read_bytes()+b"x")
            with self.assertRaises(ValueError):
                wav_loop(bad)
