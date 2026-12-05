import unittest
from bdsp_save_version_length_audit import version_index
class VersionLookupTests(unittest.TestCase):
    def test_range(self):
        self.assertEqual(version_index(37,2),0)
        self.assertEqual(version_index(38,2),1)
        for v,n in ((36,2),(39,2),(37,0),(0xffffffff,3),(0x80000000,3)):
            self.assertIsNone(version_index(v,n))
