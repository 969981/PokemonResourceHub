import struct
import unittest
from bdsp_roaming_header_copy_boundary import fixture,A,C,D,K,CORE_SIZE,CALC_SIZE,SEEDS
from bdsp_native_rng_replay import OBJ
class HeaderCopyBoundaryTests(unittest.TestCase):
    def test_fixture(self):
        for seed in SEEDS:
            b=fixture(seed)
            self.assertEqual(struct.unpack_from("<Q",b,A+24)[0],OBJ+C)
            self.assertEqual(struct.unpack_from("<Q",b,A+16)[0],OBJ+K)
            self.assertEqual(struct.unpack_from("<I",b,C+24)[0],CORE_SIZE)
            self.assertEqual(struct.unpack_from("<I",b,K+24)[0],CALC_SIZE)
            self.assertEqual(struct.unpack_from("<I",b,C+32)[0],seed)
            self.assertNotEqual(b[C+32:C+36],b[D:D+4])
if __name__=="__main__":unittest.main()
