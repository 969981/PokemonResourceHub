import unittest
from bdsp_save_payload_callers import byte_array,argument_registers

class SavePayloadCallerTests(unittest.TestCase):
    def test_byte_array(self):
        self.assertTrue(byte_array(dict(kind=29,element_kind=5)))
        self.assertFalse(byte_array(dict(kind=29,element_kind=8)))
        self.assertFalse(byte_array(dict(kind=29,element_kind=5,byref=True)))
    def test_parameter_candidates(self):
        p=[dict(ordinal=0,name="flag",type=dict(kind=2)),dict(ordinal=1,name="data",type=dict(kind=29,element_kind=5))]
        self.assertEqual(argument_registers(dict(is_static=False,parameters=p)),[dict(ordinal=1,name="data",register="x2")])
        self.assertEqual(argument_registers(dict(is_static=True,parameters=p)),[dict(ordinal=1,name="data",register="x1")])
        p[0]["type"]["kind"]=17
        self.assertEqual(argument_registers(dict(is_static=True,parameters=p)),[])

if __name__=="__main__":unittest.main()
