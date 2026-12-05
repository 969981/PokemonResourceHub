import unittest
from copy import deepcopy
from bdsp_roaming_codec_fragments import checksum_return,verify_primitive_differential,CHECK,ENCODE,DECODE,SEEDS

class CodecAbiTests(unittest.TestCase):
    def test_uint16_return(self):
        for raw,expected in ((0,0),(65535,65535),(65536,0),(213848,17240),(5197536,20192),(0xffffffff,65535)):
            self.assertEqual(checksum_return(raw,7),expected)
        for raw,kind in ((0,9),(-1,7),(1<<32,7),(True,7)):
            with self.assertRaises(ValueError):checksum_return(raw,kind)
    def report(self):
        cases=[]
        for root in (CHECK,ENCODE,DECODE):
            for seed in SEEDS:
                for length in (2,16,320):
                    cases.append(dict(root=root,seed=seed,length=length,matched=True,
                        status="returned",actual_sha256="a",expected_sha256="a",
                        actual_return=213848,interpreted_return=17240 if root==CHECK else None,
                        expected_return=17240 if root==CHECK else None))
        return dict(signature_supported=True,cases=cases,checksum_matches=15,encode_matches=15,decode_matches=15)
    def test_gate(self):
        r=self.report()
        self.assertTrue(verify_primitive_differential(r))
        for key,value in (("matched",False),("status","outside_allowed_window"),("actual_sha256","b"),("interpreted_return",0),("actual_return",0)):
            bad=deepcopy(r);bad["cases"][0][key]=value
            with self.assertRaises(ValueError):verify_primitive_differential(bad)
        bad=deepcopy(r);bad["cases"][0]=bad["cases"][1]
        with self.assertRaises(ValueError):verify_primitive_differential(bad)
        bad=deepcopy(r);bad["checksum_matches"]=14
        with self.assertRaises(ValueError):verify_primitive_differential(bad)
if __name__=="__main__":unittest.main()
