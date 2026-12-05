import unittest
from bdsp_roaming_setter_bounds import is_move_pokemon,species_index,valid_index
class SetterBoundsTests(unittest.TestCase):
    def test_sign(self):
        self.assertTrue(is_move_pokemon(0))
        self.assertTrue(is_move_pokemon(0x7fffffff))
        self.assertFalse(is_move_pokemon(0x80000000))
        self.assertFalse(is_move_pokemon(0xffffffff))
        for x in (-1,0x100000000,True):
            with self.assertRaises(ValueError):is_move_pokemon(x)
    def test_species(self):
        self.assertEqual(species_index(481),0)
        self.assertEqual(species_index(488),1)
        self.assertIsNone(species_index(482))
    def test_bounds(self):
        self.assertTrue(valid_index(0,1))
        for x,n in ((0,0),(2,2),(0xffffffff,3),(-1,3)):
            self.assertFalse(valid_index(x,n))
