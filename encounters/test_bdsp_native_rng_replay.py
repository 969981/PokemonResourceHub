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

if __name__=="__main__":unittest.main()
