import unittest
from bdsp_roaming_battle_dispatch import VALUES, EXPECTED_BOUNDARIES
from bdsp_roaming_lifecycle_core import BtlResult, battle_result_binding_verified
from bdsp_roaming_persistence_audit import graph

class BattleEnumTests(unittest.TestCase):
    def test_coverage(self):
        self.assertEqual(set(VALUES),set(range(10))|{0xffffffff})
        self.assertEqual(EXPECTED_BOUNDARIES,44)
        self.assertEqual({v.value for v in BtlResult},set(range(10)))
    def test_exact_registration(self):
        row=dict(definition_index=9787,kind=17,type_index=60523,name="BtlResult",
                 namespace="Dpr.Battle.Logic",image="Assembly-CSharp.dll",
                 members={e.name:e.value for e in BtlResult})
        self.assertTrue(battle_result_binding_verified(row))
        self.assertFalse(battle_result_binding_verified(row|{"definition_index":9788}))
        self.assertFalse(battle_result_binding_verified(row|{"members":{}}))
    def test_extended_result_fallback(self):
        table=dict(targets=[{"target":100+i*4} for i in range(7)],fallback=200)
        for v in (8,9,0xffffffff):
            edges,_=graph({46385516:("br","x9")},{0x3ddab0c:table},v)
            self.assertEqual(edges[46385516],(200,))

if __name__=="__main__":
    unittest.main()
