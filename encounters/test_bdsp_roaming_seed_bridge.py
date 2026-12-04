import unittest
import struct
from bdsp_roaming_seed_bridge import expected_payload,VECTORS,unique_entry

class SeedBridgeTests(unittest.TestCase):
    def test_full_width(self):
        for s in VECTORS:
            a=expected_payload(s)
            self.assertEqual(struct.unpack_from("<Q",a,16)[0],s)
            self.assertEqual(struct.unpack_from("<Q",a,32)[0],s)
            self.assertEqual(a[:16]+a[24:32]+a[40:],bytes([0xa5])*112)
        for s in (-1,1<<64,True):
            with self.assertRaises(ValueError):expected_payload(s)
    def test_unique_origin(self):
        x=dict(register="x6",alternatives=[dict(status="entry_live_in")])
        y=dict(register="x22",alternatives=[dict(status="register_copy",source=x)])
        self.assertEqual(unique_entry(y),"x6")
        y["alternatives"].append(dict(status="entry_live_in"))
        self.assertIsNone(unique_entry(y))
if __name__=="__main__":unittest.main()
