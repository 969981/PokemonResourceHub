import tempfile
import unittest
import wave
import struct
from pathlib import Path
from tools.audio_render_plan import plan,ms_to_frame
from tools.audio_pcm_render import render,digest

def write(path,values,rate=1000,channels=1):
    with wave.open(str(path),"wb") as w:
        w.setparams((channels,2,rate,0,"NONE","not compressed"))
        w.writeframes(struct.pack("<"+"h"*len(values),*values))

def read(path):
    with wave.open(str(path),"rb") as w:
        data=w.readframes(w.getnframes())
        return struct.unpack("<"+"h"*(len(data)//2),data)

class AudioRenderTests(unittest.TestCase):
    def test_sample_rounding(self):
        self.assertEqual(ms_to_frame("0.5",1000),1)
        self.assertEqual(ms_to_frame("-0.5",1000),-1)
        self.assertEqual(ms_to_frame("1.25",48000),60)
        self.assertEqual(ms_to_frame("1000.01",44100),44100)

    def test_negative_start_and_output_crop(self):
        sources={"a":dict(rate=1000,channels=1,frames=10)}
        p=plan(1000,1,4,sources,[dict(source="a",source_start=1,frames=7,at=-2)],(1,4))
        self.assertEqual((p["clips"][0]["source_start"],p["clips"][0]["at"],p["clips"][0]["frames"]),(3,0,4))
        self.assertEqual(p["loop_frames"],[1,4])
        self.assertTrue(p["loop_end_exclusive"])

    def test_two_tracks_overlap_and_silence(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            a,b=root/"a.wav",root/"b.wav"
            write(a,[1000,2000,3000,4000])
            write(b,[100,200,300])
            spec=dict(rate=1000,channels=1,frames=8,sources={"a":str(a),"b":str(b)},
                      clips=[dict(source="a",source_start=0,frames=4,at=1),
                             dict(source="b",source_start=0,frames=3,at=3)],loop_frames=[1,6])
            r=render(spec,root/"out.wav",block_frames=2)
            self.assertEqual(read(root/"out.wav"),(0,1000,2000,3100,4200,300,0,0))
            self.assertEqual(r["clipped_samples"],0)
            self.assertEqual(r["output_sha256"],digest(root/"out.wav"))
            self.assertFalse(r["loop_metadata_embedded"])
            r2=render(spec,root/"out2.wav",block_frames=7)
            self.assertEqual(r["output_sha256"],r2["output_sha256"])

    def test_stereo_gain_clipping(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); a=root/"a.wav"
            write(a,[20000,-20000,1000,-1000],channels=2)
            spec=dict(rate=1000,channels=2,frames=2,sources={"a":str(a)},
                      clips=[dict(source="a",source_start=0,frames=2,at=0)]*2)
            r=render(spec,root/"out.wav",block_frames=1)
            self.assertEqual(read(root/"out.wav"),(32767,-32768,2000,-2000))
            self.assertEqual(r["clipped_samples"],2)
            spec["clips"]=[dict(source="a",source_start=1,frames=1,at=0,gain_db=-6.020599913279624)]
            render(spec,root/"gain.wav")
            self.assertEqual(read(root/"gain.wav"),(500,-500,0,0))

    def test_invalid_and_overwrite_protection(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); a=root/"a.wav"; out=root/"out.wav"
            write(a,[1,2,3])
            spec=dict(rate=1000,channels=1,frames=3,sources={"a":str(a)},
                      clips=[dict(source="a",source_start=0,frames=4,at=0)])
            with self.assertRaises(ValueError):
                render(spec,out)
            self.assertFalse(out.exists())
            spec["clips"][0]["frames"]=3
            for target in (a,):
                with self.assertRaises(ValueError):
                    render(spec,target)
            spec["loop_frames"]=[2,4]
            with self.assertRaises(ValueError):
                render(spec,out)
            del spec["loop_frames"]
            render(spec,out)
            with self.assertRaises(ValueError):
                render(spec,out)
