import tempfile
import unittest
import sqlite3
from contextlib import closing
from pathlib import Path
from resourcehub.importers.sv_ui_candidates import classify,index_db

class SvUiTests(unittest.TestCase):
    def test_classification(self):
        for name,expected in [("pm0025_00_00","pokemon_candidate"),("npc_007","character_candidate"),
                              ("TrainerFace_01","character_candidate"),("button_bg","unclassified"),
                              ("pokemon_trainer","ambiguous")]:
            self.assertEqual(classify({"name":name})[0],expected)
        self.assertEqual(classify({"name":"frame","source_path":"appli/data/trainer/a.arc"})[0],"context_review")
    def test_db_preserves_unknowns(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            row=dict(source_path="a.arc",member_chain=[0],ordinal=0,name="npc_01",category="character_candidate",classification_evidence="texture_name")
            index_db(out,[row])
            with closing(sqlite3.connect(out/"CharacterResourceCandidates.sqlite")) as db:
                self.assertEqual(db.execute("SELECT character_id,species_id,status FROM candidate").fetchone(),(None,None,"not_selected"))

    def test_db_releases_file_handles(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            index_db(out,[])
            path=out/"CharacterResourceCandidates.sqlite"
            renamed=out/"renamed.sqlite"
            path.rename(renamed)
            renamed.unlink()
            self.assertFalse(renamed.exists())
