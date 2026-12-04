import unittest
from bdsp_roaming_header_export_candidates import byte_carrier,select_signature,anchors
class HeaderExportCandidateTests(unittest.TestCase):
    def test_carriers(self):
        self.assertEqual(byte_carrier({"kind":29,"element_kind":5}),"byte_array")
        self.assertEqual(byte_carrier({"kind":29,"element_kind":5,"byref":True}),"byref_byte_array")
        self.assertIsNone(byte_carrier({"kind":29,"element_kind":9}))
        self.assertIsNone(byte_carrier({"kind":9}))
        self.assertEqual(byte_carrier({"kind":15}),"pointer_element_unresolved")
    def test_signature(self):
        s={"return_type":{"kind":1},"parameters":[{"ordinal":0,"name":"buf","type":{"kind":29,"element_kind":5}}]}
        self.assertEqual(select_signature(s),[{"role":"parameter","ordinal":0,"name":"buf","carrier":"byte_array"}])
    def test_access_not_proof(self):
        rows=[{"operation":"ldr","operands":"x8, [x19, #0x18]"},{"operation":"str","operands":"x8, [sp, #0x20]"},{"operation":"add","operands":"x8, x19, #0x20"}]
        self.assertEqual(anchors({"instructions":rows}),rows[:1])
if __name__=="__main__":unittest.main()
