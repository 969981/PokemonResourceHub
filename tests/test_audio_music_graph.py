import sqlite3
import unittest
from contextlib import closing
from tools.music_graph_core import build_graph, write_graph

def obj(i, t):
    return dict(id=i, type=t, offset=0, size=4)

def edge(s,t,r,domain="object"):
    return dict(source_id=s,target_id=t,relation=r,target_domain=domain,status="unverified",evidence="fixture")

def bank(path, objects, edges, game="HOME"):
    return dict(game=game,version="1",repository="local",revision="r",native_path=path,
                kind="bank",status="bank_indexed",hirc=dict(bank_id=1,bank_version=145,
                objects=objects,music_graph=dict(edges=edges)))

class GraphTests(unittest.TestCase):
    def test_cross_bank_and_cycle(self):
        rows=[bank("a.bnk",[obj(1,4),obj(2,3)],[edge(1,2,"event_action"),edge(2,3,"play_target")]),
              bank("b.bnk",[obj(3,11)],[edge(3,7,"track_media","media"),edge(3,1,"clip_event")]),
              dict(game="HOME",version="1",repository="local",revision="r",native_path="7.wem",
                   media_id="7",kind="loose_wem",status="inventoried",media_sha256="fixture")]
        g=build_graph(rows)
        self.assertEqual([e["resolution"] for e in g["edges"]],
                         ["local","cross_bank_candidate","inventory_match","cross_bank_candidate"])
        self.assertEqual(len(g["reachability"]),1)
        self.assertEqual(g["reachability"][0]["media_id"],"7")
        with closing(sqlite3.connect(":memory:")) as db, db:
            write_graph(db,g)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM music_edge").fetchone()[0],4)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM music_reachability").fetchone()[0],1)
            write_graph(db,g)

    def test_scope_and_ambiguity(self):
        root=bank("a",[obj(1,4)],[edge(1,2,"event_action")])
        foreign=bank("foreign",[obj(2,3)],[],game="ZA")
        self.assertEqual(build_graph([root,foreign])["edges"][0]["resolution"],"external_or_missing")
        same=bank("b",[obj(2,3)],[])
        duplicate=bank("c",[obj(2,3)],[])
        self.assertEqual(build_graph([root,same,duplicate])["edges"][0]["resolution"],"ambiguous_or_wrong_type")
        local=bank("a",[obj(1,4),obj(2,3)],[edge(1,2,"event_action")])
        self.assertEqual(build_graph([local,same])["edges"][0]["resolution"],"local")
