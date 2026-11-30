import shutil
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from tools.audio_pcm_render import render,digest
from tools.audio_playlist_preview import concatenate
from tools.audio_variant_export import batch_export


def fixture(root):
    source=root/"source.wav"
    with wave.open(str(source),"wb") as w:
        w.setparams((1,2,1000,0,"NONE","not compressed"))
        w.writeframes(struct.pack("<6h",100,200,300,400,500,600))
    return dict(rate=1000,channels=1,frames=6,sources={"a":str(source)},
                source_wav_sha256={"a":digest(source)},clips=[dict(source="a",source_start=0,at=0,frames=6)],
                reference_evidence=dict(segment_object_key=1,entry_frame=1,exit_frame=5))


class PlaylistBatchTests(unittest.TestCase):
    def test_cue_window_join_and_loop(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); a=fixture(root)
            b=dict(a,reference_evidence=dict(segment_object_key=2,entry_frame=2,exit_frame=6))
            p=concatenate([a,b],cue_only=True,loop_segments=[1,2])
            self.assertEqual(p["frames"],8)
            self.assertEqual(p["loop_frames"],[4,8])
            self.assertEqual(p["reference_evidence"]["segment_boundaries"][1]["output_window"],[4,8])
            render(p,root/"joined.wav",block_frames=3)
            with wave.open(str(root/"joined.wav"),"rb") as w:
                self.assertEqual(struct.unpack("<8h",w.readframes(8)),(200,300,400,500,300,400,500,600))

    def test_preserve_envelope_and_segment_end(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); a=fixture(root)
            a["clips"][0]["envelopes"]=[[dict(frame=0,amplitude=0.,interpolation_raw=4),
                                       dict(frame=4,amplitude=1.,interpolation_raw=9)]]
            p=concatenate([a,a],cue_only=True)
            render(p,root/"joined.wav",block_frames=2)
            with wave.open(str(root/"joined.wav"),"rb") as w:
                self.assertEqual(struct.unpack("<8h",w.readframes(8)),(50,150,300,500)*2)

    def test_join_identity_guards(self):
        with tempfile.TemporaryDirectory() as td:
            a=fixture(Path(td))
            for b in (dict(a,rate=2000),dict(a,source_wav_sha256={"a":"f"*64}),dict(a,source_wav_sha256={})):
                with self.assertRaises(ValueError):
                    concatenate([a,b])
            with self.assertRaises(ValueError):
                concatenate([a],loop_segments=[0,2])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"requires ffmpeg/ffprobe")
    def test_batch_export_complete_and_partial(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); a=fixture(root)
            rows=[dict(variant_index=i,selection={},plan=a) for i in range(2)]
            m=batch_export(dict(count=2,variants=rows),root/"batch")
            self.assertTrue(m["complete"])
            self.assertEqual(m["verified"],2)
            self.assertEqual(m["results"][0]["pcm_validation"]["output_pcm"]["pcm_s16le_sha256"],
                             m["results"][1]["pcm_validation"]["output_pcm"]["pcm_s16le_sha256"])
            self.assertTrue((root/"batch"/"manifest.json").is_file())
            with self.assertRaises(FileExistsError):
                batch_export(dict(count=2,variants=rows),root/"batch")
            rows[1]=dict(rows[1],plan=dict(a,source_wav_sha256={"a":"f"*64}))
            m=batch_export(dict(count=2,variants=rows),root/"partial","wav")
            self.assertFalse(m["complete"])
            self.assertEqual(m["verified"],1)
            self.assertFalse((root/"partial"/"variant_0001.wav").exists())
