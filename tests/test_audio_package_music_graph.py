from contextlib import closing
import io
import struct
import tempfile
import sqlite3
import unittest
from pathlib import Path
from tools.audio_nested_banks import bank_index
from tools.audio_package_music_graph import build
from tools.audio_package_database import write_audit
from tools.audio_name_evidence import wwise_id
from tools.wwise_audio_index import hirc_index


def chunk(tag, data):
    return tag+struct.pack("<I",len(data))+data


def obj(kind, oid, body):
    return struct.pack("<BII",kind,len(body)+4,oid)+body


def bank(bid, objects):
    return chunk(b"BKHD",struct.pack("<II",145,bid))+chunk(b"HIRC",struct.pack("<I",len(objects))+b"".join(objects))


def nested(bid, objects, package="p"):
    h=bank_index(io.BytesIO(bank(bid,objects)))
    return dict(status="indexed",hirc_status=h["hirc_status"],hirc=h["hirc"],
                bank_id_matches_package=True,package=package,language_id=0,
                package_bank_id=str(bid),offset=100,media_ids=["40"],media=[])


class PackageMusicGraphTests(unittest.TestCase):
    def setUp(self):
        self.name="PLAY_BGM_FIXTURE"
        self.event=wwise_id(self.name)
        self.primary=hirc_index(bank(1,[obj(4,self.event,struct.pack("<BI",1,20))]))
        self.sound=obj(2,30,struct.pack("<IBIIB",1,0,40,0,0))
        self.action=obj(3,20,struct.pack("<HIB",0x0403,30,0))
        self.source=dict(game="LA",revision="rev",bank=dict(git_blob="blob"))
        self.names=dict(revision="rev",bank_blob="blob",source_blob="names",
                        names=[dict(name=self.name,event_id=self.event,byte_offset=10)])

    def test_cross_bank_scope_and_names(self):
        b=nested(2,[self.action,self.sound])
        g=build(self.primary,dict(banks=[b]),[],self.source,self.names)
        self.assertEqual(g["edges"][0]["resolution"],"cross_bank_candidate")
        self.assertEqual(g["edges"][-1]["resolution"],"same_bank_embedded_inventory")
        self.assertEqual(g["reachability"][0]["path_evidence"],["cross_bank_candidate"])
        self.assertEqual(g["reachability"][0]["media_id"],"40")
        self.assertEqual(g["event_names"][0]["name"],self.name)
        self.assertEqual(build(self.primary,dict(banks=[b]),[],dict(self.source,revision="other"),self.names)["event_names"],[])

    def test_collision_does_not_resolve(self):
        a=nested(2,[self.action,self.sound])
        b=nested(3,[self.action,self.sound],"q")
        g=build(self.primary,dict(banks=[a,b]),[],self.source)
        self.assertEqual(g["edges"][0]["resolution"],"ambiguous_or_wrong_type")
        self.assertEqual(len(g["edges"][0]["target_candidates"]),2)
        self.assertEqual(g["reachability"],[])

    def test_nested_hirc_failure_preserves_inventory(self):
        raw=chunk(b"BKHD",struct.pack("<II",145,2))+chunk(b"HIRC",b"bad")
        result=bank_index(io.BytesIO(raw))
        self.assertEqual(result["hirc_status"],"failed")
        self.assertEqual(result["media"],[])

    def test_sqlite_graph(self):
        g=build(self.primary,dict(banks=[nested(2,[self.action,self.sound])]),[],self.source,self.names)
        report=dict(game="LA",version="1",repository="fixture",revision="rev",bank_blob="blob",
                    schema_version=5,packages=[],entries=[],nested_bank_inventory=dict(banks=[]),
                    music_event_graph=g)
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            write_audit(report,out)
            with closing(sqlite3.connect(out/"multi_package_bgm_audit.sqlite")) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM event_bank").fetchone()[0],2)
                self.assertEqual(db.execute("SELECT count(*) FROM event_name").fetchone()[0],1)
                self.assertEqual(db.execute("SELECT count(*) FROM event_reachability").fetchone()[0],1)
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
