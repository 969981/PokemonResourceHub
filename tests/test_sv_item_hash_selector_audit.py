import unittest
from resourcehub.mapping.sv_item_hash_selector_audit import native_hash,move_wide,contiguous_wide,CONTROLS

def wide(op,reg,shift,imm):
    return op | ((shift//16)<<21) | (imm<<5) | reg

class NativeHashTests(unittest.TestCase):
    def test_original_seed_controls(self):
        for token,h in CONTROLS.items():
            self.assertEqual(native_hash(token),h)
        self.assertEqual(native_hash("IconName"),0x0f118c60df121c53)
        self.assertEqual(native_hash("item_dummy"),0xbb599c8f62d39d3d)
        self.assertNotEqual(native_hash("item_332"),native_hash("item_0332"))

    def test_adjacent_constant(self):
        value=native_hash("IconName")
        words=[wide(0xd2800000,3,0,value&0xffff)]
        words += [wide(0xf2800000,3,k,(value>>k)&0xffff) for k in (16,32,48)]
        self.assertEqual(list(contiguous_wide(words,0))[-1],(3,value,3))

    def test_movn_and_shift(self):
        self.assertEqual(list(contiguous_wide([wide(0x92800000,7,32,0x1234)],0)),
                         [(0,0xffffedcbffffffff,7)])
        self.assertEqual(list(contiguous_wide([wide(0xd2800000,2,48,0x1234)],0)),
                         [(0,0x1234000000000000,2)])

    def test_no_interleaved_register_guess(self):
        words=[wide(0xd2800000,2,0,1),wide(0xf2800000,3,16,2),wide(0xf2800000,2,32,3)]
        self.assertEqual(list(contiguous_wide(words,0)),[(0,1,2)])
        self.assertEqual(list(contiguous_wide(words,1)),[])
        self.assertIsNone(move_wide(0x52800000))
        self.assertEqual(list(contiguous_wide([wide(0xd2800000,31,0,1)],0)),[])
if __name__=="__main__":unittest.main()
