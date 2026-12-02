import unittest
from fractions import Fraction
from bdsp_roaming_movement_reference import ZoneRow
from bdsp_roaming_transition_matrix import transition_matrix

class TransitionMatrixTests(unittest.TestCase):
    def test_directed(self):
        rows=[ZoneRow(10,(20,)),ZoneRow(20,(30,)),ZoneRow(30,(20,))]
        ids,m=transition_matrix(rows)
        self.assertEqual(ids,[10,20,30])
        self.assertEqual(m[0],[Fraction(0),Fraction(31,32),Fraction(1,32)])
        self.assertEqual(m[1][0],Fraction(1,32))
        self.assertTrue(all(sum(row)==1 for row in m))
    def test_invalid(self):
        for rows in ([ZoneRow(10,(10,)),ZoneRow(20,(10,))],
                     [ZoneRow(10,(30,)),ZoneRow(20,(10,))],
                     [ZoneRow(10,()),ZoneRow(20,(10,))]):
            with self.assertRaises(ValueError):transition_matrix(rows)
if __name__=="__main__":unittest.main()
