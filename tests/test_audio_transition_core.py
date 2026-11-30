import unittest
from tools.audio_transition_core import matching_rules,choose_rule,synchronization,transition_evidence,describe_transition,ANY

def fixture():
    def rule(i,src,dst,transition=None):
        return dict(object_key=1,rule_index=i,parser_status="unique_rule_suffix_candidate",
                    source_ids=src,destination_ids=dst,
                    source=dict(sync_type=3,fade_ms=100,curve=4,offset_ms=-20,cue_filter=0,post_exit_raw=0),
                    destination=dict(entry_type=0,fade_ms=100,curve=4,offset_ms=20,cue_filter=0,pre_entry_raw=0),
                    transition_object=transition)
    segment=dict(object_key=2,status="unique_suffix_candidate",entry_ms=100,exit_ms=5100,
                 tempo_bpm=120,beats_per_bar=3,beat_value=4,grid_period_ms=250,grid_offset_ms=50)
    return dict(music_composition=dict(rules=[rule(0,[ANY],[ANY]),rule(1,[100],[200],dict(segment_id=300)),
                                             rule(2,[0],[200])],segments=[segment]),
                music_event_graph=dict(objects=[dict(object_key=k,object_id=i,bank_key=1,object_type=t)
                    for k,i,t in ((1,900,13),(2,100,10),(3,200,10),(4,300,10))]))

class TransitionCoreTests(unittest.TestCase):
    def test_match_exact_wildcard_and_absent(self):
        r=fixture()
        m=matching_rules(r,1,100,200)
        self.assertEqual(m["status"],"ambiguous")
        self.assertEqual([x["rule_index"] for x in m["candidates"]],[0,1])
        with self.assertRaises(ValueError):
            choose_rule(m)
        self.assertEqual(choose_rule(m,1)["rule_index"],1)
        self.assertEqual(choose_rule(matching_rules(r,1,0,200))["rule_index"],2)
        self.assertEqual(matching_rules(r,1,100,0)["status"],"no_match")

    def test_sync_meter_and_grid(self):
        s=fixture()["music_composition"]["segments"][0]
        for code,expected in ((0,600),(1,650),(2,1600),(3,1100),(7,5100)):
            self.assertEqual(synchronization(s,code,600)["position_ms"],expected)
        self.assertEqual(synchronization(s,3,600,strict_next=False)["position_ms"],600)
        self.assertEqual(synchronization(dict(s,beat_value=8),3,600)["position_ms"],850)
        self.assertEqual(synchronization(dict(s,tempo_bpm=123),3,100)["position_fraction"],[24100,41])

    def test_invalid_context(self):
        r=fixture()
        s=r["music_composition"]["segments"][0]
        for code in (4,5,6,8,9):
            with self.assertRaises(ValueError):
                synchronization(s,code,600)
        with self.assertRaises(ValueError):
            synchronization(s,3,5100)
        with self.assertRaises(ValueError):
            matching_rules(r,1,999,200)
        r["music_event_graph"]["objects"][2]["bank_key"]=2
        with self.assertRaises(ValueError):
            matching_rules(r,1,100,200)

    def test_transition_segment_and_fade_evidence(self):
        r=fixture()
        result=describe_transition(r,1,100,200,600,1)
        self.assertEqual(result["transition_segment_object_key"],4)
        self.assertEqual(result["synchronization"]["position_ms"],1100)
        self.assertEqual(result["source_fade"]["offset_ms"],-20)
        self.assertFalse(result["fade_offsets_applied"])
        self.assertFalse(result["native_transitions_applied"])
        r["music_event_graph"]["objects"][3]["bank_key"]=2
        with self.assertRaises(ValueError):
            transition_evidence(r,1,100,200,1)
