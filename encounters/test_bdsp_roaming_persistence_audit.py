import unittest
from bdsp_roaming_persistence_audit import graph,reachable,path_to

class PersistenceAuditTests(unittest.TestCase):
    def test_branch_overapproximation(self):
        ops={0:("b.eq","#0x8"),4:("ret",""),8:("ret","")}
        e,u=graph(ops,{},0)
        seen,exits=reachable(e,0)
        self.assertEqual(set(seen),{0,4,8})
        self.assertEqual(path_to(seen,8),[0,8])
        self.assertEqual(exits,[])
    def test_unknown_indirect(self):
        e,u=graph({0:("br","x0")},{},0)
        self.assertEqual(u,[0])
        self.assertEqual(e[0],())
    def test_result_guard(self):
        pc=46384380
        ops={pc:("b.ne","#0x2c3ca8c")}
        self.assertEqual(graph(ops,{},5)[0][pc],(pc+4,))
        self.assertEqual(graph(ops,{},4)[0][pc],(0x2c3ca8c,))
    def test_cycle_and_window_exit(self):
        seen,exits=reachable({0:(4,),4:(0,8)},0)
        self.assertEqual(set(seen),{0,4,8})
        self.assertEqual(exits,[8])

if __name__=="__main__":
    unittest.main()
