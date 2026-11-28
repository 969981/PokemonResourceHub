import json
import tempfile
import unittest
from pathlib import Path
from resourcehub.importers.supplemental_images import stage

class SwshSupplementTests(unittest.TestCase):
    def fixture(self, root, records, **overrides):
        summary=dict(counts=dict(assets=15407,png_links=15407,flyt_seen=3066,flyt_PARSED=3066),
                     errors=0,uv_rect_candidates=len(records),
                     subrect_candidates=sum(not r["full_texture"] for r in records),
                     pixel_exact=15406)
        summary.update(overrides)
        (root/"manifest.json").write_text(json.dumps(summary),encoding="utf-8")
        (root/"atlas_uv_candidates.jsonl").write_text("".join(json.dumps(r)+"\n" for r in records),encoding="utf-8")

    def test_zero_delta_is_audit_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.fixture(root,[dict(full_texture=True)])
            out=root/"out"
            stage("SWSH",root,out)
            audit=json.loads((out/"zero-delta-audit.json").read_text())
            self.assertEqual(audit["status"],"no_subrect_candidates")
            self.assertEqual(audit["files"],0)
            self.assertEqual(audit["upstream_summary"]["pixel_exact"],15406)
            self.assertFalse((out/"manifest.json").exists())

    def test_bad_evidence_fails_closed(self):
        cases=[([],{}),([dict(full_texture=True)],{"errors":1}),
               ([dict(full_texture=True)],{"uv_rect_candidates":2}),
               ([dict(full_texture=True)],{"subrect_candidates":1}),
               ([dict(full_texture=False)],{})]
        for records,overrides in cases:
            with self.subTest(records=records,overrides=overrides), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                self.fixture(root,records,**overrides)
                with self.assertRaises(ValueError):
                    stage("SWSH",root,root/"out")
