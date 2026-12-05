import unittest
import struct
from bdsp_roaming_personalrnd_storage import fixture,C,A,H,R,HEADER
from bdsp_native_rng_replay import OBJ

class PersonalRndStorageTests(unittest.TestCase):
    def test_fixture(self):
        for pointer,length in ((False,0),(True,0),(True,1),(True,2)):
            b=fixture(pointer,length)
            self.assertEqual(struct.unpack_from("<Q",b,C+32)[0],OBJ+A)
            self.assertEqual(struct.unpack_from("<Q",b,A+24)[0],OBJ+H if pointer else 0)
            self.assertEqual(struct.unpack_from("<I",b,H+24)[0],length)
            self.assertEqual(struct.unpack_from("<I",b,R+24)[0],2)
            self.assertEqual(b[HEADER:HEADER+4],bytes([0xa5])*4)
if __name__=="__main__":unittest.main()
