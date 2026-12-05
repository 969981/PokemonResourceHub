import unittest
from bdsp_roaming_seed_producer import stored_seed
class SeedProducerTests(unittest.TestCase):
    def test_width(self):
        for v,want in ((0,0),(0xffffffff,0xffffffff),(0x100000000,0),(0x1122334455667788,0x55667788),(0xffffffffffffffff,0xffffffff)):
            self.assertEqual(stored_seed(v),want)
        for v in (-1,1<<64,True):
            with self.assertRaises(ValueError):stored_seed(v)
if __name__=="__main__":unittest.main()
