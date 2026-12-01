import unittest
from bdsp_room_audit import match_rooms

class TestBDSPRoomAudit(unittest.TestCase):
    def test_exact_and_ambiguous(self):
        regions={"A":[dict(monsno=1,version=1),dict(monsno=50,version=1)],"B":[dict(monsno=2,version=2)]}
        rand=[dict(id=1,FileName="A"),dict(id=2,FileName="A"),dict(id=3,FileName="B")]
        special=[dict(id=3,monsno=3,version=3,Dspecialrate=0,Pspecialrate=1)]
        pokemon=[dict(monsno=1,flagrate=[1]*6),dict(monsno=50,flagrate=[0]*6),dict(monsno=2,flagrate=[1]*6)]
        refs={"bd":{1:[(1,0,1,2)],2:[(2,0,1,2)]},"sp":{1:[(1,0,1,2)],2:[(3,1,1,2)]}}
        r=match_rooms(regions,rand,special,pokemon,refs)
        self.assertEqual((r["exact_rooms"],r["unique_exact"],r["unique_region_exact"]),(2,1,2))
        self.assertEqual([x["randmark"] for x in r["rooms"][0]["candidates"]],[1,2])
        self.assertEqual(r["forms"]["3:1"]["counts"],{"bd":0,"sp":1})
        self.assertFalse(r["runtime_verified"])
    def test_no_exact_match(self):
        r=match_rooms({"A":[dict(monsno=1,version=1)]},[dict(id=1,FileName="A")],[],
                      [dict(monsno=1,flagrate=[1]*6)],{"bd":{1:[(2,0,1,2)]},"sp":{1:[(2,0,1,2)]}})
        self.assertEqual(r["exact_rooms"],0)
        self.assertEqual(r["rooms"][0]["score"],4)
