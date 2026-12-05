import struct
import unittest
from bdsp_roaming_lifecycle_core import GetPokeStatus, transition, move, resolve_type
from bdsp_roaming_movement_reference import ZoneRow

class FakeNSO:
    def __init__(self, data=4241, kind=0x11):
        self.data=data
        self.kind=kind
    def ptr(self, va):
        if va != 0x1008:
            raise ValueError("unexpected pointer")
        return 0x2000
    def read(self, va, n):
        if (va,n)!=(0x2000,12):
            raise ValueError("unexpected read")
        return struct.pack("<QI", self.data, self.kind << 16)

class LifecycleCoreTests(unittest.TestCase):
    def test_all_states(self):
        for s in GetPokeStatus:
            self.assertEqual(transition(s,"league")["status"],1 if s.value==2 else s.value)
            self.assertEqual(transition(s,"event_add")["permitted"],s.value!=3)
            self.assertEqual(transition(s,"walk")["status"],s.value)
            self.assertEqual(transition(s,"fly")["status"],s.value)
    def test_unknown_rejected(self):
        for v in (-1,4,255,True,1.0):
            with self.assertRaises(ValueError):
                transition(v,"league")
        with self.assertRaises(ValueError):
            transition(1,"battle")
    def test_movement_boundary(self):
        rows=(ZoneRow(10,(20,)),ZoneRow(20,(10,)))
        for s in (0,2,3):
            self.assertEqual(move(rows,0,s),0)
        self.assertEqual(move(rows,0,1,branch_roll=1,neighbor_index=0),1)
    def test_type_binding(self):
        self.assertEqual(resolve_type(FakeNSO(),0x1000,2,1,5000)["definition_index"],4241)
        for nso in (FakeNSO(5000),FakeNSO(kind=8)):
            with self.assertRaises(ValueError):
                resolve_type(nso,0x1000,2,1,5000)
        with self.assertRaises(ValueError):
            resolve_type(FakeNSO(),0x1000,2,2,5000)

if __name__=="__main__":
    unittest.main()
