import struct
import tempfile
import unittest
import wave
from pathlib import Path
from tools.audio_clip_envelope import native_envelope, compile_envelope, repeat_parts
from tools.audio_pcm_render import render
from test_audio_segment_renderer import fixture
from tools.audio_segment_renderer import segment_plan


class ClipEnvelopeTests(unittest.TestCase):
    def test_periodic_extension(self):
        c=dict(play_at_ms=3.,begin_trim_ms=-2.,end_trim_ms=3.,source_duration_ms=5.)
        origin,parts=repeat_parts(c,1000,5)
        self.assertEqual(origin,1)
        self.assertEqual(parts,[dict(source_start=3,at=1,frames=2),dict(source_start=0,at=3,frames=5),dict(source_start=0,at=8,frames=3)])
        with self.assertRaises(ValueError):
            repeat_parts(c,1000,5,max_parts=2)

    def test_modern_volume_and_fade(self):
        p=[dict(from_raw=0.,to_raw=-1.,interpolation_raw=4),dict(from_raw=.004,to_raw=0.,interpolation_raw=9)]
        e=compile_envelope(native_envelope(0,p,1000))
        self.assertEqual([e(i) for i in range(5)],[0,.25,.5,.75,1])
        with self.assertRaises(ValueError):
            native_envelope(1,p,1000)
        with self.assertRaises(ValueError):
            native_envelope(3,p,1000)

    def test_cropped_envelope_and_block_invariance(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); source=root/"a.wav"
            with wave.open(str(source),"wb") as w:
                w.setparams((1,2,1000,0,"NONE","not compressed"))
                w.writeframes(struct.pack("<6h",*[1000]*6))
            e=[dict(frame=0,amplitude=0.,interpolation_raw=4),dict(frame=4,amplitude=1.,interpolation_raw=9)]
            spec=dict(rate=1000,channels=1,frames=4,sources={"a":str(source)},
                      clips=[dict(source="a",source_start=0,at=-2,frames=6,envelopes=[e])])
            a=render(spec,root/"a1.wav",block_frames=1)
            b=render(spec,root/"a2.wav",block_frames=3)
            self.assertEqual(a["output_sha256"],b["output_sha256"])
            with wave.open(str(root/"a1.wav"),"rb") as w:
                self.assertEqual(struct.unpack("<4h",w.readframes(4)),(500,750,1000,1000))

    def test_segment_extended_automation(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); report,mapping=fixture(root)
            c=report["music_composition"]
            c["tracks"][0]["automation_count"]=1
            c["automation"]=[dict(object_key=2,automation_index=0,clip_index=0,type_raw=3)]
            c["automation_points"]=[dict(object_key=2,automation_index=0,clip_index=0,point_index=i,
                                         from_raw=t,to_raw=v,interpolation_raw=4)
                                    for i,(t,v) in enumerate(((0.,0.),(.004,1.)))]
            p=segment_plan(report,1,mapping,{2:0.,3:0.},1000,1,accept_reference=True,extended_clips=True)
            render(p,root/"mix.wav")
            with wave.open(str(root/"mix.wav"),"rb") as w:
                self.assertEqual(struct.unpack("<12h",w.readframes(12)),(0,1,2,4,10,12,5,6,7,8,0,0))
