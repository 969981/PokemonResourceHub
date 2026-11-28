import struct
import tempfile
import unittest
from pathlib import Path
from resourcehub.importers.home_delta import audit, materialize

def png(root, rel, tag):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + struct.pack(">II", 1, 1) + tag)

class HomeDeltaTests(unittest.TestCase):
    def test_dedup_and_stage(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            src, base = root/"src", root/"base"
            png(base, "core/a.png", b"a")
            for rel, tag in [("core/a.png", b"a"), ("native_names/a.png", b"a"),
                             ("ui/a.png", b"b"), ("ui/b.png", b"b")]:
                png(src, rel, tag)
            report = audit(src, base)
            self.assertEqual(report["missing_paths"], 3)
            self.assertEqual(report["counts"], {"existing_content_alias":1,
                "new_unique_payload":1, "delta_content_alias":1})
            dest = root/"out"
            materialize(report, src, dest)
            self.assertEqual([p.relative_to(dest).as_posix() for p in dest.rglob("*.png")], ["ui/a.png"])
            self.assertTrue(all(r["mapping_status"] == "archive_path_only" for r in report["rows"]))

    def test_drift_and_extra_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            src, base = Path(d)/"src", Path(d)/"base"
            png(src, "core/a.png", b"a")
            png(base, "core/a.png", b"b")
            with self.assertRaisesRegex(ValueError, "drift"):
                audit(src, base)
            png(base, "core/a.png", b"a")
            png(base, "core/b.png", b"b")
            with self.assertRaisesRegex(ValueError, "baseline-only"):
                audit(src, base)

if __name__ == "__main__":
    unittest.main()
