import shutil
import tempfile
import unittest
from pathlib import Path
from tools.audio_segment_coverage import assess,static_contexts
from tools.audio_segment_batch import prepare
from tools.audio_segment_export import render_batch
from test_audio_source_mapping import audit_fixture

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"requires ffmpeg and ffprobe")
class SegmentCoverageTests(unittest.TestCase):
    def test_static_dynamic_blocked_coverage(self):
        with tempfile.TemporaryDirectory() as td:
            r,root,out,sha,target=audit_fixture(Path(td),"wav")
            c=r["music_composition"]
            r["music_event_graph"]=dict(objects=[dict(object_key=999,object_type=10)])
            a=assess(r)
            self.assertEqual(a["status_counts"],{"static_candidate":1,"blocked":1})
            self.assertEqual(static_contexts(a,-3.)[1]["gains_db"],{"2":-3.,"3":-3.})
            self.assertFalse(a["files_reverified"])
            c["tracks"][0]["parameter_node"]["track_type"]="Random"
            c["tracks"][0]["subtrack_count"]=2
            self.assertEqual(assess(r)["segments"][0]["status"],"selection_required")
            c["clips"][0]["payload_status"]="unresolved"
            self.assertIn("missing_decoded_source",assess(r)["segments"][0]["blockers"])

    def test_static_context_to_verified_export(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); r,root,out,sha,target=audit_fixture(base,"wav")
            batch=prepare(r,root,out,static_contexts(assess(r),0.))
            result=render_batch(batch,base/"exports","flac")
            self.assertTrue(result["complete"])
            self.assertEqual(result["verified"],1)
            self.assertTrue((base/"exports"/"segment_1.flac").is_file())

    def test_dedup_preserves_loop_distinction_and_partial(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); r,root,out,sha,target=audit_fixture(base,"wav")
            batch=prepare(r,root,out,static_contexts(assess(r),0.))
            a=batch["segments"][0]
            def copy_row(key,loop):
                p=dict(a["plan"],loop_frames=loop,
                       reference_evidence=dict(a["plan"]["reference_evidence"],segment_object_key=key))
                return dict(segment_object_key=key,status="planned",plan=p)
            rows=[a,copy_row(10,None),copy_row(11,[2,10]),dict(segment_object_key=12,status="unresolved",error="missing")]
            result=render_batch(dict(segments=rows,count=4),base/"exports","wav")
            self.assertFalse(result["complete"])
            self.assertEqual((result["verified"],result["unique_outputs"],result["duplicate_segments"]),(3,2,1))
            self.assertEqual(result["results"][1]["duplicate_of_segment"],1)
            self.assertEqual(result["results"][1]["output"],result["results"][0]["output"])
            self.assertNotEqual(result["results"][2]["output"],result["results"][0]["output"])
            self.assertEqual(result["results"][3]["status"],"unresolved")

    def test_unverified_and_mixed_formats(self):
        with tempfile.TemporaryDirectory() as td:
            r,root,out,sha,target=audit_fixture(Path(td),"wav")
            row=r["entries"][0]
            row["pcm_validation"]["status"]="lossy_duration_channels_verified"
            self.assertIn("unverified_lossless_source",assess(r)["segments"][0]["blockers"])
            with self.assertRaises(ValueError):
                static_contexts(assess(r),float("nan"))
            import copy
            row["pcm_validation"]["status"]="pcm_exact"
            second=copy.deepcopy(row)
            second["media_sha256"]="b"*64
            second["selected_payload"]["media_sha256"]="b"*64
            for k in ("output_pcm","decoder_pcm"):
                second["pcm_validation"][k]["sample_rate"]=2000
            r["entries"].append(second)
            r["music_composition"]["clips"][1]["payload_sha256"]="b"*64
            self.assertIn("mixed_source_formats",assess(r)["segments"][0]["blockers"])
