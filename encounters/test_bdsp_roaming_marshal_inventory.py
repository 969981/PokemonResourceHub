import unittest
from bdsp_roaming_marshal_inventory import anchored_call, marshal_alias, save_alias, anchors

class MarshalInventoryTests(unittest.TestCase):
    def test_exact_call(self):
        a=dict(owner="Marshal",namespace="System.Runtime.InteropServices",name="SizeOf")
        call=dict(site=12,target=24,operation="bl",aliases=[a])
        self.assertTrue(marshal_alias(a))
        self.assertEqual(anchored_call({"calls":[call]},12,24,"Marshal","SizeOf",a["namespace"]),call)
        with self.assertRaises(ValueError):anchored_call({"calls":[call]},12,25,"Marshal","SizeOf",a["namespace"])
        self.assertFalse(marshal_alias(a|{"namespace":"Other"}))
        self.assertFalse(marshal_alias(a|{"name":"Foo"}))
        self.assertTrue(save_alias(dict(owner="PlayerWork",name="VerifySaveData")))
        self.assertFalse(save_alias(dict(owner="BattleManager",name="Update")))
    def test_wrong_owner_fails(self):
        with self.assertRaises(ValueError):anchors(dict(root=0,aliases=[]),{},{})

if __name__=="__main__":unittest.main()
