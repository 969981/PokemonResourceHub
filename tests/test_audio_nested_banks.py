from contextlib import closing
import hashlib
import io
import sqlite3
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from tools.audio_nested_banks import bank_index, inventory
from tools.audio_package_database import write_audit
from tools.audio_media_evidence import classify


def chunk(tag, data):
    return tag + struct.pack("<I", len(data)) + data


def fixture(sample=0):
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setparams((1,2,48000,0,"NONE","not compressed"))
        w.writeframes(struct.pack("<h",sample)*48)
    return f.getvalue()


def bank(mid, payload, bank_id=100, version=145):
    return (chunk(b"BKHD",struct.pack("<II",version,bank_id))
            + chunk(b"DIDX",struct.pack("<III",mid,0,len(payload)))
            + chunk(b"DATA",payload))


class NestedBankTests(unittest.TestCase):
    def test_bank_index_and_bounds(self):
        b = bank(1,fixture())
        r = bank_index(io.BytesIO(b))
        self.assertEqual(r["bank_id"],"100")
        m = r["media"][0]
        self.assertEqual(b[m["bank_offset"]:m["bank_offset"]+m["size"]],fixture())
        for bad in (b[:-1], b+chunk(b"DIDX",b""), bank(1,fixture(),version=88)):
            with self.assertRaises(ValueError):
                bank_index(io.BytesIO(bad))

    def test_scoped_inventory_and_database(self):
        a, b = fixture(), fixture(1)
        first, second = bank(1,a), bank(1,b,101)
        malformed = b"bad"
        package = first+second+malformed
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            path = out/"source.pck"
            path.write_bytes(package)
            def entry(mid,offset,data):
                return dict(section="bank",media_id=str(mid),language_id=0,offset=offset,size=len(data))
            entries = [entry(100,0,first),entry(101,len(first),second),
                       entry(102,len(first)+len(second),malformed)]
            nested = inventory({"source":path},{"source":entries},{1})
            self.assertEqual(nested["bank_status_counts"],{"indexed":2,"bank_failed":1})
            self.assertEqual(nested["matched_media_count"],2)
            self.assertNotEqual(nested["banks"][0]["media"][0]["media_sha256"],
                                nested["banks"][1]["media"][0]["media_sha256"])
            primary = dict(origin="bank_didx_data",**classify(io.BytesIO(a)))
            report = dict(game="fixture",version="1",repository="fixture",revision="fixture",
                          bank_blob="fixture",schema_version=4,
                          packages=[dict(package="source",package_sha256=hashlib.sha256(package).hexdigest())],
                          entries=[dict(media_id="1",status="container_verified",payload_evidence=[primary])],
                          nested_bank_inventory=nested)
            write_audit(report,out)
            with closing(sqlite3.connect(out/"multi_package_bgm_audit.sqlite")) as db:
                for table,count in (("nested_bank",3),("nested_candidate",2),("payload",2),("primary_candidate",1)):
                    self.assertEqual(db.execute("SELECT count(*) FROM "+table).fetchone()[0],count)
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
            write_audit(report,out)

    def test_unmatched_media_not_hashed(self):
        data = bank(99,fixture())
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/"pck"
            p.write_bytes(data)
            r = inventory({"p":p},{"p":[dict(section="bank",media_id="100",
                          language_id=0,offset=0,size=len(data))]},{1})
            self.assertEqual(r["banks"][0]["media_count"],1)
            self.assertEqual(r["matched_media_count"],0)
