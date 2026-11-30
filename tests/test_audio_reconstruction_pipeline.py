from contextlib import closing
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from tools.audio_reconstruction_pipeline import run
from tools.audio_rendered_catalog import collect,write_index
from test_audio_source_mapping import audit_fixture

def fixture(base,game="LA"):
    report,root,_,sha,target=audit_fixture(base,"wav")
    report.update(game=game,version="1",revision="a"*40)
    audit=base/"audit.json"
    audit.write_text(json.dumps(report),encoding="utf-8")
    return audit,root

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"requires ffmpeg and ffprobe")
class PipelineTests(unittest.TestCase):
    def test_pipeline_and_resume(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); audit,root=fixture(base)
            out=base/"pipeline"
            a=run(audit,root,out,gain_db=-3,fmt="wav")
            self.assertTrue(a["complete_static_candidates"])
            b=run(audit,root,out,gain_db=-3,fmt="wav",resume=True)
            self.assertEqual(b["reused"],1)
            self.assertEqual(b["verified"],1)
            with self.assertRaises(ValueError):
                run(audit,root,out,gain_db=0,fmt="wav",resume=True)

    def test_resume_tamper_is_not_verified(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); audit,root=fixture(base)
            out=base/"pipeline"
            run(audit,root,out,gain_db=0,fmt="wav")
            target=out/"music"/"segment_1.wav"
            data=target.read_bytes()+b"x"
            target.write_bytes(data)
            result=run(audit,root,out,gain_db=0,fmt="wav",resume=True)
            self.assertEqual(result["verified"],0)
            self.assertFalse(result["complete_static_candidates"])
            self.assertEqual(target.read_bytes(),data)

    def test_multi_game_catalog(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); roots=[]
            for game in ("LA","SV"):
                folder=base/game; folder.mkdir()
                audit,root=fixture(folder,game)
                out=folder/"pipeline"
                run(audit,root,out,gain_db=0,fmt="wav")
                roots.append(out)
            doc=collect(roots)
            self.assertEqual(doc["verified"],2)
            target=base/"index.sqlite"
            write_index(doc,target)
            with closing(sqlite3.connect(target)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM source_scope").fetchone()[0],2)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM segment").fetchone()[0],2)
            with self.assertRaises(ValueError):
                collect([roots[0],roots[0]])

    def test_no_static_candidates(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); audit,root=fixture(base)
            doc=json.loads(audit.read_text())
            doc["music_composition"]["tracks"][0]["parameter_node"]["track_type"]="Random"
            doc["music_composition"]["tracks"][0]["subtrack_count"]=2
            audit.write_text(json.dumps(doc))
            result=run(audit,root,base/"pipeline",gain_db=0)
            self.assertEqual(result["static_candidates"],0)
            self.assertFalse(result["complete_all_segments"])
