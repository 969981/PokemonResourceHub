import unittest
from tools.audio_bdsp_names import parse_header, GROUPS
from tools.audio_name_evidence import wwise_id

class BDSPNamesTests(unittest.TestCase):
    def test_scope_and_hash(self):
        def c(name):
            return f"static const AkUniqueID {name} = {wwise_id(name)}U;"
        groups="".join("namespace "+g+" {"+f"static const AkUniqueID GROUP = {wwise_id(g)}U;"
                       +"namespace STATE {"+c("NONE")+"}}"
                       for g in GROUPS)
        text="namespace AK { namespace EVENTS {"+c("PLAY_BGM")+c("PLAY_SE")+"}"
        text+="namespace STATES {"+groups+"}}"
        r=parse_header(text)
        self.assertEqual(r["event_count"],2)
        self.assertEqual(len(r["music_events"]),1)
        self.assertTrue(r["music_events"][0]["hash_matches"])
        self.assertEqual(len(r["music_state_groups"]),4)
        self.assertEqual(r["media_mapping"],"not_verified")
        with self.assertRaises(ValueError):
            parse_header(text[:-1])
