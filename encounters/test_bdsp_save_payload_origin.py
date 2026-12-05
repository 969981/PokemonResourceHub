import unittest
from bdsp_save_payload_callers import trace_origin

class SavePayloadOriginTests(unittest.TestCase):
    def test_copy_chain_and_call_return(self):
        ops={4:("bl","#0x80"),8:("mov","x19, x0"),12:("mov","x1, x19")}
        defs={("x1",16):{12},("x19",12):{8},("x0",8):{4}}
        got=trace_origin(ops,lambda r,s:defs.get((r,s)),{4:[dict(target=128)]},"x1",16)
        end=got["alternatives"][0]["source"]["alternatives"][0]["source"]["alternatives"][0]
        self.assertEqual(end["status"],"possible_return_value")
        self.assertEqual(end["call_targets"],[dict(target=128)])
    def test_clobber_is_not_return(self):
        got=trace_origin({4:("bl","#0x80")},lambda r,s:{4},{},"x1",8)
        self.assertEqual(got["alternatives"][0]["status"],"caller_saved_clobber")
    def test_unreachable_and_live_in(self):
        self.assertEqual(trace_origin({},lambda r,s:None,{},"x0",8)["status"],"no_direct_cfg_path")
        got=trace_origin({},lambda r,s:{-1},{},"x0",8)
        self.assertEqual(got["alternatives"],[dict(status="entry_live_in")])
    def test_load_and_narrow_copy_not_proven(self):
        ops={4:("ldr","x0, [x19, #0x20]"),8:("mov","w0, w1")}
        got=trace_origin(ops,lambda r,s:{4,8},{},"x0",12)
        self.assertEqual([a["status"] for a in got["alternatives"]],["memory_load_unresolved","unresolved_definition"])
    def test_cycle_and_null(self):
        got=trace_origin({4:("mov","x0, x0")},lambda r,s:{4},{},"x0",4)
        self.assertEqual(got["alternatives"][0]["source"]["status"],"cycle_or_depth_limit")
        got=trace_origin({4:("mov","x0, xzr")},lambda r,s:{4},{},"x0",8)
        self.assertEqual(got["alternatives"][0]["status"],"null_constant")

if __name__=="__main__":unittest.main()
