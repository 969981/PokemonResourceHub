import struct
import sqlite3
import unittest
from tools.audio_track_parameters import Reader, parse_track_node
from tools.audio_music_composition import build, write_composition


def var(v):
    out=[v&127]
    v>>=7
    while v:
        out.insert(0,128|(v&127))
        v>>=7
    return bytes(out)


def fixture():
    prefix=struct.pack("<BBBBBIIB",0,0,0,0,0,8,10,0)
    prefix+=struct.pack("<BBBBI",0,0,0,0,0)
    prefix+=struct.pack("<BBHBB",0,0,0,0,0)
    state=var(1)+var(300)+bytes([2,1])
    state+=var(1)+struct.pack("<IB",100,2)+var(2)+struct.pack("<IIII",11,21,12,22)
    rtpc=struct.pack("<HIBB",1,500,0,2)+var(130)+struct.pack("<IBH",600,0,2)
    rtpc+=struct.pack("<ffIffI",0.,-6.,4,100.,0.,9)
    return prefix+state+rtpc+struct.pack("<Bi",2,500)


class StateRtpcTests(unittest.TestCase):
    def test_varint(self):
        for v in (0,127,128,300,16384,0xffffffff):
            self.assertEqual(Reader(var(v),0).var(),v)
        for bad in (b"\x80",b"\x81"*5,b"\x90\x80\x80\x80\x00"):
            with self.assertRaises(ValueError):
                Reader(bad,0).var()

    def test_nonempty_state_and_rtpc(self):
        r=parse_track_node(fixture(),0,145)
        self.assertEqual(r["status"],"standard_subset_exact_end")
        self.assertEqual(r["track_type"],"Sequence")
        self.assertEqual(r["state_properties"][0]["parameter_id"],300)
        self.assertEqual(r["state_groups"][0]["states"][1]["state_instance_id"],22)
        self.assertEqual(r["rtpc_curves"][0]["parameter_id"],130)
        self.assertEqual(r["rtpc_curves"][0]["points"][0]["to_raw"],-6.)

    def test_truncated_state_rtpc(self):
        raw=fixture()
        for i in range(len(raw)):
            r=parse_track_node(raw[:i],0,145)
            self.assertEqual(r["status"],"unresolved")
            self.assertNotIn("track_type",r)

    def test_scoped_refs_and_database(self):
        r=parse_track_node(fixture(),0,145)
        p=dict(music_tracks=[dict(track_id=88,parameter_node=r)])
        g=dict(banks=[],objects=[
            dict(bank_key=1,object_id=88,object_type=11,object_key=1),
            dict(bank_key=1,object_id=10,object_type=10,object_key=2),
            dict(bank_key=2,object_id=8,object_type=8,object_key=3)])
        c=build(p,dict(banks=[]),g,[])
        self.assertEqual(c["counts"]["state_entries"],2)
        self.assertEqual(c["counts"]["rtpc_points"],2)
        self.assertEqual([x["resolution"] for x in c["parameter_refs"]],["local_candidate","cross_bank_candidate"])
        self.assertFalse(c["parameter_refs"][0]["effective_gain_calculated"])
        with sqlite3.connect(":memory:") as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("CREATE TABLE event_object(object_key INTEGER PRIMARY KEY)")
            db.executemany("INSERT INTO event_object VALUES (?)",[(1,),(2,),(3,)])
            write_composition(db,c)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM composition_rtpc_points").fetchone()[0],2)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
