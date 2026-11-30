import json
import unittest
from tools.audio_multi_packages import plan, ROOT

class MultiPackagesTests(unittest.TestCase):
    def test_global_match_and_ambiguity(self):
        def e(mid,lang=0,section="stream"):
            return dict(media_id=str(mid),language_id=lang,section=section)
        r=plan({1:{2},2:{1},3:{0},4:{2}},
               {"Stream.pck":[e(1),e(2),e(3,section="bank")],
                "DLC.pck":[e(2),e(4)]})
        self.assertEqual([x["status"] for x in r],["unique_stream_candidate","ambiguous_stream",
                         "missing_stream_or_embedded","unique_stream_candidate"])
        self.assertEqual(r[3]["candidates"][0]["package"],"DLC.pck")
        self.assertEqual(len(r[1]["candidates"]),2)

    def test_pinned_registry(self):
        doc=json.loads((ROOT/"catalog/audio_multi_packages.json").read_text(encoding="utf-8"))
        self.assertEqual(len(doc["sources"]),5)
        self.assertEqual(sum(len(s["packages"]) for s in doc["sources"]),12)
        self.assertEqual(sum(len(p["files"]) for s in doc["sources"] for p in s["packages"] if p["archive"]),55)
        self.assertEqual(sum(len(p["files"]) for s in doc["sources"] for p in s["packages"] if not p["archive"]),5)
        for s in doc["sources"]:
            for p in s["packages"]:
                if p["archive"]:
                    self.assertEqual([int(f["path"].split(".")[-1]) for f in p["files"]],
                                     list(range(1,len(p["files"])+1)))
