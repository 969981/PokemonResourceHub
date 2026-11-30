import struct
import unittest
from tools.audio_bdsp_state_paths import state_groups, state_candidates, leaf_paths

def chunk(tag,data):
    return tag+struct.pack("<I",len(data))+data

class StatePathTests(unittest.TestCase):
    def test_stmg_prefix(self):
        data=chunk(b"BKHD",struct.pack("<II",135,1))
        data+=chunk(b"STMG",struct.pack("<fHHIIIIIII", -96.,64,128,1,10,0,1,20,21,1000)+b"tail")
        r=state_groups(data)
        self.assertEqual(r["groups"][0]["transitions"],[dict(from_id=20,to_id=21,time_ms=1000)])
        self.assertEqual(r["consumed_bytes"],36)
        with self.assertRaises(ValueError):
            state_groups(data[:-5])

    def test_state_path_media_and_scope(self):
        tree=dict(status="unique_suffix_candidate",container_id=3,groups=[dict(group_id=100,group_type=1)],
                  nodes=[dict(index=0,level=0,parent_index=-1,key=0,status="internal"),
                         dict(index=1,level=1,parent_index=0,key=200,target_id=4,status="local_music_object")])
        names=dict(music_events=[dict(name="PLAY_BGM",id=1)],
                   music_state_groups=[dict(name="BGM_FIELD",group_id=100,states=[dict(name="DAY",id=200)])])
        def e(s,t,r,domain="object"):
            return dict(source_id=s,target_id=t,relation=r,target_domain=domain,status="local")
        index=dict(objects=[dict(id=i,type=t) for i,t in [(1,4),(2,3),(3,12),(4,10),(5,11)]],
                   music_switches=[tree],music_graph=dict(edges=[e(1,2,"event_action"),e(2,3,"play_target"),
                   e(3,4,"switch_target"),e(4,5,"segment_track"),e(5,99,"track_media","media")]))
        result=state_candidates(index,names)
        self.assertEqual(result["media_ids"],[99])
        self.assertEqual(result["state_names_matched"],1)
        self.assertEqual(result["paths"][0]["named_states"],[dict(group="BGM_FIELD",state="DAY")])
        index["objects"].append(dict(id=4,type=10))
        self.assertEqual(state_candidates(index,names)["media_ids"],[])
        tree["groups"][0]["group_type"]=0
        self.assertEqual(state_candidates(index,names)["paths"],[])
