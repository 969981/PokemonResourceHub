import importlib.util
import struct
import unittest
from bdsp_native_rng_replay import classify,candidate_step,execute,OBJ

class NativeRngReplayTests(unittest.TestCase):
    def test_candidate_comparison_requires_all_vectors(self):
        a,b=0x0123456789abcdef,0xfedcba9876543210
        total,x,y=candidate_step(a,b,(24,16,37))
        rows=[dict(status="returned",input_state=[a,b],state_offset=16,
            state_candidates={"16":[x,y]},return_u32=total&0xffffffff)]
        self.assertTrue(any(m["rotations"]==(24,16,37) for m in classify(rows)))
        rows.append(dict(status="instruction_limit"))
        self.assertEqual(classify(rows),[])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"),"unicorn not installed")
    def test_native_return_and_memory_guard(self):
        code=struct.pack("<2I",0xd2800540,0xd65f03c0) # mov x0,#42; ret
        r,_=execute({0x1000:code},0x1000,bytes(128),(OBJ,0,0))
        self.assertEqual(r["status"],"returned")
        self.assertEqual(r["return_u32"],42)
        # ldr x0,[x0,#128]; ret: mapped page but outside synthetic object
        code=struct.pack("<2I",0xf9404000,0xd65f03c0)
        r,_=execute({0x1000:code},0x1000,bytes(128),(OBJ,0,0))
        self.assertNotEqual(r["status"],"returned")

    def test_bound_rule_discrimination(self):
        from bdsp_native_rng_replay import classify_bound_samples
        rows=[dict(pointer_offset=16,status="returned",state_transition_match=True,raw_u32=raw,bound=b,return_u32=raw%b)
            for raw,b in ((123456789,6),(0xfedcba98,25),(0x80000000,32))]
        self.assertEqual(classify_bound_samples(rows),[dict(pointer_offset=16,rule="modulo",samples=3)])
        rows[-1]["state_transition_match"]=False
        self.assertEqual(classify_bound_samples(rows),[])

    def test_chain_stops_on_first_mismatch(self):
        from unittest.mock import patch
        from bdsp_native_rng_replay import chain_replay,expected_word
        model=dict(state_offset=16,rotations=(24,16,37),output="high32")
        def emulate(windows,entry,obj,registers):
            a,b=struct.unpack_from("<QQ",obj,16)
            value,x,y=expected_word(a,b,model)
            after=bytearray(obj);struct.pack_into("<QQ",after,16,x,y)
            return dict(status="returned",return_u32=value),bytes(after)
        with patch("bdsp_native_rng_replay.execute",side_effect=emulate):
            rows=chain_replay({},model,[(1,2)],steps=8)
        self.assertEqual(rows[0]["matched_steps"],8)
        with patch("bdsp_native_rng_replay.execute",return_value=(dict(status="instruction_limit",return_u32=0),bytes(128))):
            rows=chain_replay({},model,[(1,2)],steps=8)
        self.assertEqual(rows[0]["matched_steps"],0)
        self.assertEqual(rows[0]["failures"][0]["step"],0)

if __name__=="__main__":unittest.main()
