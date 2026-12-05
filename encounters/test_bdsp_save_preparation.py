import unittest
from bdsp_save_preparation import expected_ops,validate_fields,PATHS

class SavePreparationTests(unittest.TestCase):
    def test_parallel_anchors(self):
        for root,start,save in PATHS:
            ops=expected_ops(start)
            self.assertEqual(ops[start+16],("bl","#0x1732fc8"))
            self.assertEqual(ops[start+36],("bl","#0x1a8c2f0"))
            self.assertEqual(ops[start+44],("bl","#0x2cebff0"))
    def test_field_identity(self):
        f={"registered_field_candidates":[
             dict(definition_index=4178,field="_writeSrcBuffer",offset=0x820,type=dict(kind=29),is_static=False),
             dict(definition_index=11072,field="MP_SaveIndex",offset=0x48,type=dict(kind=8),is_static=False)],
           "save_read_witnesses":[dict(root=r,save_call=c) for r,_,c in PATHS]}
        validate_fields(f)
        f["registered_field_candidates"][0]["is_static"]=True
        with self.assertRaises(ValueError):validate_fields(f)
if __name__=="__main__":unittest.main()
