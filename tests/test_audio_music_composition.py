from contextlib import closing
import struct
import sqlite3
import tempfile
import unittest
from pathlib import Path
from tools.wwise_audio_index import hirc_index
from tools.audio_package_music_graph import build as graph
from tools.audio_music_composition import build
from tools.audio_package_database import write_audit


def chunk(tag, body):
    return tag+struct.pack("<I",len(body))+body


def obj(kind, oid, body):
    return struct.pack("<BII",kind,len(body)+4,oid)+body


def bank(bid, objects):
    return hirc_index(chunk(b"BKHD",struct.pack("<II",145,bid))+
                      chunk(b"HIRC",struct.pack("<I",len(objects))+b"".join(objects)))


def track(duplicate=False):
    s=struct.pack("<IBIIB",0x20001,2,123,100,0)
    sources=s*(2 if duplicate else 1)
    clips=struct.pack("<III4d",0,123,0,-10.,10.,-5.,1000.)+struct.pack("<III4d",1,0,999,90.,0.,0.,0.)
    return obj(11,88,struct.pack("<BI",0,2 if duplicate else 1)+sources+
               struct.pack("<I",2)+clips+struct.pack("<II",2,1))


def segment():
    body=b"\0"*27+struct.pack("<II",1,88)
    body+=struct.pack("<ddfBBB",1000.,0.,140.,4,4,255)+struct.pack("<IdI",0,1000.,2)
    for marker,pos in [(0x0298DF12,100.),(0x5BBBD648,900.)]:
        body+=struct.pack("<Id",marker,pos)+b"\0"
    return obj(10,90,body)


class MusicCompositionTests(unittest.TestCase):
    def fixture(self, duplicate=False):
        primary=bank(1,[track(duplicate),segment(),obj(4,999,b"\0")])
        nested=bank(2,[track(),obj(4,999,b"\0")])
        n=dict(banks=[dict(status="indexed",hirc_status="indexed",bank_id_matches_package=True,
                           package="p",language_id=0,package_bank_id="2",offset=100,
                           hirc=nested,media_ids=[],media=[])])
        source=dict(game="SV",revision="r",bank=dict(git_blob="b"))
        rows=[dict(media_id="123",status="decoded",media_sha256="a"*64)]
        g=graph(primary,n,rows,source)
        return build(primary,n,g,rows),g

    def test_native_timing_and_bank_scope(self):
        c,g=self.fixture()
        self.assertEqual(c["counts"]["tracks"],2)
        self.assertEqual(c["counts"]["clips"],4)
        self.assertEqual(c["counts"]["markers"],2)
        clip=c["clips"][0]
        self.assertEqual((clip["play_at_ms"],clip["begin_trim_ms"],clip["end_trim_ms"]),(-10.,10.,-5.))
        self.assertEqual(clip["payload_status"],"decoded")
        self.assertEqual(c["clips"][2]["payload_status"],"not_associated")
        self.assertEqual(c["clips"][1]["association_status"],"event_only")
        self.assertNotEqual(c["clips"][1]["event_object_key"],c["clips"][3]["event_object_key"])
        self.assertEqual(c["children"][0]["target_object_key"],clip["object_key"])
        self.assertFalse(c["rendered"])

    def test_duplicate_source_not_resolved(self):
        c,_=self.fixture(True)
        self.assertIsNone(c["clips"][0]["source_index"])
        self.assertEqual(c["clips"][0]["association_status"],"unresolved")
        self.assertEqual(c["clips"][0]["payload_status"],"not_associated")

    def test_transition_and_container_preservation(self):
        p=bank(1,[obj(13,70,b"")])
        p["music_playlists"]=[dict(container_id=70,status="unique_suffix_candidate",
                                   nodes=[dict(segment_id=90,loop=2,mode_raw=0xffffffff)])]
        p["music_transitions"]=[dict(container_id=70,status="unique_rule_suffix_candidate",
                                      rule_offset=12,rules=[dict(source_ids=[0xffffffff],
                                      destination_ids=[90],source=dict(fade_ms=100),
                                      destination=dict(fade_ms=200),transition_object=None)])]
        n=dict(banks=[])
        g=graph(p,n,[],dict(game="SV",revision="r",bank=dict(git_blob="b")))
        c=build(p,n,g,[])
        self.assertEqual(c["nodes"][0]["loop"],2)
        self.assertEqual(c["rules"][0]["source"]["fade_ms"],100)
        self.assertEqual(c["rules"][0]["source_ids"],[0xffffffff])

    def test_sqlite_timeline(self):
        c,g=self.fixture()
        report=dict(game="SV",version="1",repository="fixture",revision="r",bank_blob="b",
                    schema_version=6,packages=[],entries=[],nested_bank_inventory=dict(banks=[]),
                    music_event_graph=g,music_composition=c)
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            write_audit(report,out)
            with closing(sqlite3.connect(out/"multi_package_bgm_audit.sqlite")) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM composition_clips").fetchone()[0],4)
                self.assertEqual(db.execute("SELECT play_at_ms FROM composition_clip_timeline ORDER BY ordinal").fetchone()[0],-10.)
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
