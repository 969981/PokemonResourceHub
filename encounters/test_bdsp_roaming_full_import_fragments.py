import unittest
from bdsp_roaming_codec_fragments import host_copy
from bdsp_native_rng_replay import OBJ

class FullImportContractTests(unittest.TestCase):
    def test_full_copy_reference(self):
        source=bytes((i*37)&255 for i in range(344))
        obj=source+bytes([0xa5])*344
        a=host_copy(obj,dict(x0=OBJ+344,x1=OBJ,x2=328))
        a=host_copy(a,dict(x0=OBJ+672,x1=OBJ+328,x2=16))
        self.assertEqual(a,source*2)
    def test_outside_copy(self):
        with self.assertRaises(ValueError):
            host_copy(bytes(344),dict(x0=OBJ+328,x1=OBJ,x2=17))
if __name__=="__main__":unittest.main()
