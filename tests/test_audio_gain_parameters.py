import struct
import unittest
import math
import sqlite3
from tools.audio_gain_parameters import state_index,bus_index
from tools.audio_music_composition import build,write_composition
from tools.wwise_audio_index import hirc_index

def chunk(tag,data):
    return tag+struct.pack("<I",len(data))+data

def obj(kind,oid,body):
    return struct.pack("<BII",kind,len(body)+4,oid)+body

def bus(parent):
    return struct.pack("<I",parent)+(struct.pack("<I",50) if parent==0 else b"")+struct.pack("<BBf",1,5,-6.)

class GainEvidenceTests(unittest.TestCase):
    def test_state_exact_end(self):
        raw=struct.pack("<HHHff",2,0,7,-6.,3.)
        for v in (128,135,145):
            self.assertEqual(state_index(raw,v)["properties"][1]["value_raw"],3.)
            self.assertEqual(state_index(raw,v)["status"],"exact_end")
        for bad in (raw[:-1],raw+b"x",struct.pack("<HHf",1,0,math.nan),struct.pack("<HHHff",2,0,0,1.,2.)):
            with self.assertRaises(ValueError):
                state_index(bad,145)

    def test_bus_prefix(self):
        for parent in (0,10):
            r=bus_index(bus(parent)+b"tail",145)
            self.assertEqual(r["override_bus_id"],parent)
            self.assertEqual(r["properties"][0]["float_value_candidate"],-6.)
            self.assertEqual(r["property_prefix_end"],len(bus(parent)))
            self.assertEqual(bus_index(bus(parent)[:-1],145)["status"],"unresolved")

    def test_hirc_inventory(self):
        records=obj(1,90,struct.pack("<HHf",1,0,-6.))+obj(8,10,bus(0))
        h=hirc_index(chunk(b"BKHD",struct.pack("<II",145,1))+chunk(b"HIRC",struct.pack("<I",2)+records))
        self.assertEqual(h["states"][0]["state_instance_id"],90)
        self.assertEqual(h["buses"][0]["bus_id"],10)

    def test_chain_and_state_scope(self):
        p=dict(buses=[dict(bus_id=i,**bus_index(bus(parent),145)) for i,parent in ((10,20),(20,10),(30,0),(40,999),(50,30))],
               states=[dict(state_instance_id=90,**state_index(struct.pack("<HHf",1,0,-6.),145))],
               music_tracks=[dict(track_id=88,parameter_node=dict(state_groups=[dict(group_id=100,states=[dict(state_id=1,state_instance_id=90)])]))])
        g=dict(banks=[],objects=[dict(bank_key=1,object_id=i,object_type=typ,object_key=k)
            for k,(i,typ) in enumerate(((10,8),(20,8),(30,8),(40,8),(50,8),(90,1),(88,11)),1)])
        c=build(p,dict(banks=[]),g,[])
        self.assertEqual([r["status"] for r in c["bus_chains"]],["cycle","cycle","root_candidate","ambiguous_or_external_bus","root_candidate"])
        self.assertEqual(c["bus_chains"][-1]["chain_object_keys"],[5,3])
        self.assertEqual(c["state_entries"][0]["target_object_key"],6)
        with sqlite3.connect(":memory:") as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("CREATE TABLE event_object(object_key INTEGER PRIMARY KEY)")
            db.executemany("INSERT INTO event_object VALUES (?)",[(i,) for i in range(1,8)])
            write_composition(db,c)
            self.assertEqual(db.execute("SELECT count(*) FROM composition_bus_chains").fetchone()[0],5)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
