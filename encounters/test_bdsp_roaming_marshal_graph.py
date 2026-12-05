import unittest
from bdsp_roaming_marshal_graph import edges,check_prior

class MarshalGraphTests(unittest.TestCase):
    def test_edges(self):
        ins=[dict(site=0,operation="bl",operands="#0x80"),
             dict(site=4,operation="b",operands="#0x8"),
             dict(site=8,operation="blr",operands="x8"),
             dict(site=12,operation="b",operands="#0x100")]
        self.assertEqual(edges(ins,0,16),[
            dict(site=0,target=128,operation="bl"),
            dict(site=8,operation="blr",operands="x8"),
            dict(site=12,target=256,operation="b")])
    def test_missing_prior(self):
        with self.assertRaises(ValueError):check_prior({"inventory":{"marshal_methods":[]}})

if __name__=="__main__":unittest.main()
