import unittest
from bdsp_save_data_initializer_audit import usage_identity
class InitializerAuditTests(unittest.TestCase):
    def test_duplicate_usage(self):
        row=dict(definition_index=4180,tag=1,type_index=31431,usage_index=9091)
        report=dict(usage=dict(slots=dict(test=dict(candidates=[row,row],slot=1,cell=2))))
        self.assertEqual(usage_identity(report,"test",4180,1)["usage_index"],9091)
        report["usage"]["slots"]["test"]["candidates"].append(row|dict(tag=2))
        with self.assertRaises(ValueError):usage_identity(report,"test",4180,1)
