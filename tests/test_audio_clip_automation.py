import math
import struct
import unittest
import sqlite3
from tools.wwise_audio_index import music_track_index, clip_automation
from tools.audio_music_composition import build, write_composition


def track_body(version, tail, count=1):
    source=struct.pack("<IBIIB",0x20001,2,123,100,0)
    clip=struct.pack("<II4d",0,123,0.,0.,0.,1000.) if version==128 else struct.pack("<III4d",0,123,0,0.,0.,0.,1000.)
    return struct.pack("<BI",0,1)+source+struct.pack("<I",1)+clip+struct.pack("<II",1,count)+tail


def curve(clip=0, kind=0, points=((0.,-6.,4),(1000.,0.,9))):
    return struct.pack("<III",clip,kind,len(points))+b"".join(struct.pack("<ffI",*p) for p in points)


class ClipAutomationTests(unittest.TestCase):
    def test_versions_and_parameter_node_boundary(self):
        for version in (128,135,145):
            with self.subTest(version=version):
                raw=track_body(version,curve()+b"parameter-tail")
                r=music_track_index(raw,version)
                self.assertEqual(r["automation_status"],"parsed")
                self.assertEqual(r["automation"][0]["type_name"],"Volume")
                self.assertEqual(r["automation"][0]["points"][0]["to_raw"],-6.)
                self.assertEqual(r["automation_end_offset"],len(raw)-14)
                self.assertEqual(r["parameter_node_unparsed_bytes"],14)

    def test_enum_matrix(self):
        for kind in range(5):
            points=tuple((float(i),float(i),i) for i in range(10))
            data=curve(kind=kind,points=points)
            result,end=clip_automation(data,0,1,1)
            self.assertEqual(end,len(data))
            self.assertEqual([p["interpolation_raw"] for p in result[0]["points"]],list(range(10)))

    def test_reject_invalid_records_without_losing_clips(self):
        for tail in (curve(clip=1),curve(kind=5),curve()[:-1],curve(points=((math.nan,0.,4),)),
                     curve(points=((0.,math.inf,4),)),curve(points=((0.,0.,10),))):
            r=music_track_index(track_body(145,tail),145)
            self.assertEqual(r["automation_status"],"unresolved")
            self.assertEqual(len(r["clips"]),1)
            self.assertEqual(r["automation"],[])

    def test_raw_point_order_and_zero_count(self):
        data=curve(points=((10.,0.,4),(0.,0.,9)))
        r=music_track_index(track_body(145,data),145)
        self.assertFalse(r["automation"][0]["point_order_nondecreasing"])
        r=music_track_index(track_body(145,b"",count=0),145)
        self.assertEqual(r["automation_status"],"parsed")
        self.assertEqual(r["automation"],[])

    def test_composition_and_sqlite(self):
        t=dict(track_id=88,**music_track_index(track_body(145,curve()),145))
        g=dict(objects=[dict(bank_key=1,object_id=88,object_type=11,object_key=1)],banks=[])
        c=build(dict(music_tracks=[t]),dict(banks=[]),g,[])
        self.assertEqual(c["counts"]["automation"],1)
        self.assertEqual(c["counts"]["automation_points"],2)
        self.assertEqual(c["automation_points"][1]["clip_index"],0)
        with sqlite3.connect(":memory:") as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("CREATE TABLE event_object(object_key INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO event_object VALUES (1)")
            write_composition(db,c)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM composition_automation_points").fetchone()[0],2)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
