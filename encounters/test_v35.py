import unittest
from bdsp_underground_reconstruction import learn_policy,reconstruct

class TestBDSPReconstruction(unittest.TestCase):
    def test_order_and_suffix(self):
        levels=[(10,12),(20,22)]
        refs={"bd":{1:[(2,0,10,12),(2,0,20,22),(1,0,20,22)]},
              "sp":{1:[(2,0,10,12),(2,0,20,22),(1,0,20,22)]}}
        policy=learn_policy(refs,levels,[dict(location=1,candidates=[dict(randmark=1)])])
        doc=reconstruct("bd",{"A":[dict(monsno=2,version=1)]},{1:"A"},
                        [dict(id=1,monsno=2,version=1,Dspecialrate=1),dict(id=1,monsno=1,version=1,Dspecialrate=1)],
                        {2:[1]},levels,policy)
        self.assertEqual([(s["species"],s["level_min"]) for s in doc["areas"][0]["slots"]],[(2,10),(2,20),(1,20)])
        self.assertEqual(policy["groups"],4)
    def test_invalid_suffix(self):
        with self.assertRaises(ValueError):
            learn_policy({"bd":{1:[(2,0,10,12)]}},[(10,12),(20,22)],[])
