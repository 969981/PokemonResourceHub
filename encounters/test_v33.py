import unittest
from bdsp_progression_audit import compare

class TestBDSPProgressionAudit(unittest.TestCase):
    def test_hypotheses(self):
        region=[dict(monsno=1,version=1,zukanflag=1),dict(monsno=2,version=2,zukanflag=2),dict(monsno=3,version=3,zukanflag=6)]
        pokemon=[dict(monsno=1,flagrate=[1,0,0,0,0,0]),dict(monsno=2,flagrate=[0,2,0,0,0,0]),dict(monsno=3,flagrate=[0]*6)]
        result=compare(region,[],pokemon,{"bd":{1,2},"sp":{1,3}})
        self.assertEqual(len(result["version_hypotheses"]),6)
        best=result["version_hypotheses"][0]
        self.assertEqual((best["shared"],best["bd"],best["sp"],best["differences"]),(1,2,3,0))
        self.assertEqual(result["progression_exceptions"][0]["monsno"],3)
        self.assertIsNone(result["progression_exceptions"][0]["first_positive"])
        self.assertFalse(result["runtime_verified"])
    def test_bad_stage(self):
        with self.assertRaises(ValueError):
            compare([dict(monsno=1,version=1,zukanflag=7)],[],[],{"bd":set(),"sp":set()})
