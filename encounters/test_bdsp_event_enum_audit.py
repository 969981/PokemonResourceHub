import unittest
from bdsp_event_enum_audit import normalized,correlate

class EventEnumTests(unittest.TestCase):
    def test_names_are_candidates_only(self):
        self.assertEqual(normalized("EvCmdAddMovePoke"),normalized("CMD_ADD_MOVE_POKE"))
        e=dict(image="Assembly-CSharp.dll",name="EvCommand",namespace="Dpr",index=1,members=[
            dict(name="CMD_ADD_MOVE_POKE",value=23,token=0x04000001),
            dict(name="NotObserved",value=99,token=0x04000002)])
        m=dict(type_name="EvDataManager",name="EvCmdAddMovePoke",method_index=2,token=0x06000002)
        rows=correlate([e],[m],{23:4},{0:4})
        self.assertEqual(rows[0]["unique_handler_name_matches"],1)
        self.assertEqual(rows[0]["matches"][0]["occurrences"],4)
        self.assertEqual(correlate([e],[m,m],{23:4},{0:4})[0]["unique_handler_name_matches"],0)
if __name__=="__main__":
    unittest.main()
