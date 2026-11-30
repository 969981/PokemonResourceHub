import tempfile
import unittest
import wave
import struct
from pathlib import Path
from tools.audio_playlist_tree import playback_order,build_playlist
from tools.audio_playlist_preview import concatenate
from tools.audio_pcm_render import render,digest

def report():
    def node(i,parent,children,seg,mode,loop=1):
        return dict(object_key=1,container_kind="playlist",node_index=i,parent_index=parent,
                    child_count=children,segment_id=seg,mode_raw=mode,loop=loop,loop_min=0,loop_max=0)
    return dict(music_composition=dict(containers=[dict(object_key=1,container_kind="playlist",status="unique_suffix_candidate")],
                nodes=[node(0,-1,2,0,0),node(1,0,0,100,0xffffffff,2),node(2,0,2,0,2),
                       node(3,2,0,200,0xffffffff),node(4,2,0,300,0xffffffff)]),
                music_event_graph=dict(objects=[dict(object_key=k,object_id=i,bank_key=1,object_type=t)
                    for k,i,t in ((1,900,13),(2,100,10),(3,200,10),(4,300,10))]))

class PlaylistTreeTests(unittest.TestCase):
    def test_tree_order_and_repeat(self):
        r=report()
        o=playback_order(r,1,choices={2:[[4,3]]})
        self.assertEqual([x["segment_object_key"] for x in o["order"]],[2,2,4,3])
        self.assertFalse(o["original_playback_verified"])

    def test_context_bounds_and_local_scope(self):
        r=report()
        with self.assertRaises(ValueError):
            playback_order(r,1)
        with self.assertRaises(ValueError):
            playback_order(r,1,choices={2:[[4,3]]},limit=3)
        r["music_composition"]["nodes"][1]["loop"]=0
        with self.assertRaises(ValueError):
            playback_order(r,1,choices={2:[[4,3]]})
        self.assertEqual(len(playback_order(r,1,choices={2:[[4,3]]},loop_overrides={1:1})["order"]),3)
        r["music_event_graph"]["objects"][1]["bank_key"]=2
        with self.assertRaises(ValueError):
            playback_order(r,1,choices={2:[[4,3]]},loop_overrides={1:1})

    def test_step_selection(self):
        r=report()
        n=r["music_composition"]["nodes"][2]
        n.update(mode_raw=1,loop=2)
        o=playback_order(r,1,choices={2:[[3],[4]]})
        self.assertEqual([x["segment_object_key"] for x in o["order"]],[2,2,3,4])
        with self.assertRaises(ValueError):
            playback_order(r,1,choices={2:[[3,4],[3]]})

    def test_explicit_crossfade_samples(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            def make(name,value):
                f=root/(name+".wav")
                with wave.open(str(f),"wb") as w:
                    w.setparams((1,2,1000,0,"NONE","not compressed"))
                    w.writeframes(struct.pack("<6h",*[value]*6))
                return dict(rate=1000,channels=1,frames=6,sources={name:str(f)},source_wav_sha256={name:digest(f)},
                            clips=[dict(source=name,at=0,frames=6,source_start=0)])
            a,b=make("a",1000),make("b",2000)
            p=concatenate([a,b],crossfade_frames=[2])
            self.assertEqual(p["frames"],10)
            render(p,root/"out.wav",block_frames=3)
            with wave.open(str(root/"out.wav"),"rb") as w:
                self.assertEqual(struct.unpack("<10h",w.readframes(10)),(1000,1000,1000,1000,1000,1500,2000,2000,2000,2000))
            with self.assertRaises(ValueError):
                concatenate([a,b],crossfade_frames=[6])
            with self.assertRaises(ValueError):
                concatenate([a,b],crossfade_frames=[2],loop_segments=[0,2])
