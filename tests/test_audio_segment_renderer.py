import struct
import tempfile
import unittest
import wave
from pathlib import Path
from tools.audio_segment_renderer import clip_timing,segment_plan
from tools.audio_pcm_render import render,digest


def fixture(root):
    source=root/"source.wav"
    with wave.open(str(source),"wb") as w:
        w.setparams((1,2,1000,0,"NONE","not compressed"))
        w.writeframes(struct.pack("<10h",*range(1,11)))
    sha="a"*64
    c=dict(segments=[dict(object_key=1,status="unique_suffix_candidate",duration_ms=12.,entry_ms=2.,exit_ms=10.)],
           markers=[dict(object_key=1,marker_id=0x0298DF12,position_ms=2.),
                    dict(object_key=1,marker_id=0x5BBBD648,position_ms=10.)],
           stingers=[],children=[dict(object_key=1,target_object_key=2),dict(object_key=1,target_object_key=3)],
           tracks=[dict(object_key=k,subtrack_count=1,automation_count=0,automation_status="parsed",
                        parameter_node=dict(status="standard_subset_exact_end",track_type="Normal")) for k in (2,3)],
           automation=[],clips=[dict(object_key=k,clip_index=0,subtrack_id=0,association_status="unique_source",
                payload_status="decoded",payload_sha256=sha,event_id=0,play_at_ms=at,begin_trim_ms=2.,
                end_trim_ms=-2.,source_duration_ms=10.) for k,at in ((2,-2.),(3,2.))])
    return dict(music_composition=c),{sha:dict(path=str(source),wav_sha256=digest(source))}


class SegmentRendererTests(unittest.TestCase):
    def test_native_trim_convention(self):
        clip=dict(play_at_ms=3.,begin_trim_ms=2.,end_trim_ms=-1.,source_duration_ms=10.)
        self.assertEqual(clip_timing(clip,1000,10),dict(source_start=2,at=5,frames=7))
        with self.assertRaises(ValueError):
            clip_timing(dict(clip,begin_trim_ms=-1.),1000,10)
        with self.assertRaises(ValueError):
            clip_timing(dict(clip,end_trim_ms=1.),1000,10)
        with self.assertRaises(ValueError):
            clip_timing(clip,1000,20)

    def test_two_track_segment_pcm(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); report,mapping=fixture(root)
            p=segment_plan(report,1,mapping,{2:0.,3:0.},1000,1,accept_reference=True,loop_cues=True)
            self.assertEqual(p["loop_frames"],[2,10])
            self.assertEqual(p["frames"],12)
            self.assertFalse(p["reference_evidence"]["original_playback_verified"])
            render(p,root/"mix.wav",block_frames=3)
            with wave.open(str(root/"mix.wav"),"rb") as w:
                self.assertEqual(struct.unpack("<12h",w.readframes(12)),(3,4,5,6,10,12,5,6,7,8,0,0))

    def test_opt_in_and_dynamic_rejection(self):
        with tempfile.TemporaryDirectory() as td:
            report,mapping=fixture(Path(td))
            def run(**kw):
                return segment_plan(report,1,mapping,{2:0.,3:0.},1000,1,**kw)
            with self.assertRaises(ValueError):
                run()
            node=report["music_composition"]["tracks"][0]["parameter_node"]
            node["track_type"]="Random"
            with self.assertRaises(ValueError):
                run(accept_reference=True)
            node["track_type"]="Normal"
            node["rtpc_curves"]=[{}]
            with self.assertRaises(ValueError):
                run(accept_reference=True)
            node["rtpc_curves"]=[]
            report["music_composition"]["tracks"][0]["automation_count"]=1
            with self.assertRaises(ValueError):
                run(accept_reference=True)

    def test_source_identity_cues_and_gain_rejection(self):
        with tempfile.TemporaryDirectory() as td:
            report,mapping=fixture(Path(td))
            with self.assertRaises(ValueError):
                segment_plan(report,1,mapping,{2:0.},1000,1,accept_reference=True)
            source=next(iter(mapping.values()))
            old=source["wav_sha256"]
            source["wav_sha256"]="bad"
            with self.assertRaises(ValueError):
                segment_plan(report,1,mapping,{2:0.,3:0.},1000,1,accept_reference=True)
            source["wav_sha256"]=old
            report["music_composition"]["markers"].append(report["music_composition"]["markers"][0])
            with self.assertRaises(ValueError):
                segment_plan(report,1,mapping,{2:0.,3:0.},1000,1,accept_reference=True)

    def test_changed_source_after_plan(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); report,mapping=fixture(root)
            p=segment_plan(report,1,mapping,{2:0.,3:0.},1000,1,accept_reference=True)
            source=Path(next(iter(mapping.values()))["path"])
            raw=bytearray(source.read_bytes())
            raw[-1]^=1
            source.write_bytes(raw)
            with self.assertRaisesRegex(ValueError,"planned source WAV identity mismatch"):
                render(p,root/"mix.wav")
            self.assertFalse((root/"mix.wav").exists())
