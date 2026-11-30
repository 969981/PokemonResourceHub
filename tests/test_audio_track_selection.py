import tempfile
import unittest
from pathlib import Path
from tools.audio_track_selection import select,variants
from tools.audio_segment_renderer import segment_plan,variant_plans
from test_audio_segment_renderer import fixture


def track(key,mode,n=3,**extra):
    return dict(object_key=key,subtrack_count=n,parameter_node=dict(
        status="standard_subset_exact_end",track_type=mode,**extra))


def switch(key,values,default=9):
    return track(key,"Switch",len(values),switch=dict(group_type_raw=1,group_id=77,
                                     default_switch_id=default,associations=values))


class TrackSelectionTests(unittest.TestCase):
    def test_sequence_and_explicit_random(self):
        t=track(1,"Sequence")
        self.assertEqual([select(t,{"visit":i})["selected"] for i in range(5)],[[0],[1],[2],[0],[1]])
        r=track(1,"Random")
        self.assertEqual(select(r,{"subtrack":2})["selected"],[2])
        a=select(r,{"seed":42,"visit":3})
        self.assertEqual(a,select(r,{"seed":42,"visit":3}))
        self.assertIn(a["selected"][0],range(3))
        with self.assertRaises(ValueError):
            select(r,{"visit":3})
        with self.assertRaises(ValueError):
            select(r,{"subtrack":3})

    def test_switch_multiple_and_silent_default(self):
        t=switch(1,[5,5,6])
        self.assertEqual(select(t,{"value":5})["selected"],[0,1])
        self.assertEqual(select(t,{"use_default":True})["selected"],[])
        with self.assertRaises(ValueError):
            select(t,{"value":7})

    def test_bounded_shared_switch_variants(self):
        ts=[track(1,"Random",2),switch(2,[5,6]),switch(3,[5,7])]
        vs=variants(ts,4)
        self.assertEqual(len(vs),4)
        self.assertTrue(all(v[2]["value"]==v[3]["value"] for v in vs))
        self.assertEqual({v[2]["value"] for v in vs},{5,9})
        with self.assertRaises(ValueError):
            variants(ts,3)

    def test_segment_selected_variant_only(self):
        with tempfile.TemporaryDirectory() as td:
            report,mapping=fixture(Path(td))
            c=report["music_composition"]
            t=c["tracks"][0]
            t["subtrack_count"]=2
            t["parameter_node"]["track_type"]="Sequence"
            clip=dict(c["clips"][0],clip_index=1,subtrack_id=1,play_at_ms=0.)
            c["clips"].append(clip)
            p=segment_plan(report,1,mapping,{2:0.,3:0.},1000,1,accept_reference=True,
                           selection={2:{"visit":1}})
            self.assertEqual([r["clip_index"] for r in p["reference_evidence"]["clip_timing"]
                              if r["track_object_key"]==2],[1])
            self.assertEqual(len(p["clips"]),2)
            v=variant_plans(report,1,mapping,{2:0.,3:0.},1000,1,accept_reference=True)
            self.assertEqual(v["count"],2)
            self.assertEqual([r["selection"][2]["subtrack"] for r in v["variants"]],[0,1])
