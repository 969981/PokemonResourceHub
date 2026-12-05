"""Native-evidence BDSP seeded RNG reference, not a full Pokemon generator."""
import argparse
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import MASK,CTOR,NEXT,BOUNDED,OBJ,execute,checked_windows,candidate_step

GAMMA=0x9e3779b97f4a7c15
MUL1=0xbf58476d1ce4e5b9
MUL2=0x94d049bb133111eb
SEED_START=25003480
SEED_END=25003608
def mix64(z):
    z&=MASK
    z=((z^(z>>30))*MUL1)&MASK
    z=((z^(z>>27))*MUL2)&MASK
    return z^(z>>31)

def seed_state(seed):
    a=mix64(seed+GAMMA);b=mix64(seed+2*GAMMA)
    return (a if a or b else 1),b

class NativeSeededRng:
    def __init__(self,seed):
        if not 0<=seed<=MASK:raise ValueError("seed must be uint64")
        self.s0,self.s1=seed_state(seed)
    def next_uint(self):
        total,self.s0,self.s1=candidate_step(self.s0,self.s1,(24,16,37))
        return total>>32
    def get_rand(self,max_value):
        if not 1<=max_value<=0xffffffff:raise ValueError("positive uint32 bound required")
        return self.next_uint()%max_value

def seed_replay(windows):
    seeds=[0,1,2,0x12345678,0xffffffff,0x100000000,0x8000000000000000,MASK,
           (-GAMMA)&MASK,(-2*GAMMA)&MASK]
    # Deterministic additional synthetic seeds; no game-derived vectors.
    seeds+= [((i+1)*0x123456789abcdef)&MASK for i in range(54)]
    rows=[]
    for seed in seeds:
        expected=seed_state(seed)
        # Begin after object allocation and base ctor. The original arithmetic is
        # untouched; only the proven live-in object/seed registers are supplied.
        r,after=execute(windows,SEED_START,bytes(128),(0,0,0),
            extra_registers={"x19":OBJ,"x20":seed},stop_before=SEED_END)
        actual=struct.unpack_from("<QQ",after,32)
        ok=r["status"]=="reached_boundary" and expected==actual
        rows.append(dict(seed=hex(seed),expected=list(map(hex,expected)),actual=list(map(hex,actual)),
            status=r["status"],matched=ok,executed=r["executed"]))
    return rows

def full_sequence_replay(windows,seeds):
    rows=[]
    bounds=(6,25,32,1,0xffffffff,6,32,25)*8
    for seed in seeds:
        ref=NativeSeededRng(seed)
        obj=bytearray(160)
        struct.pack_into("<Q",obj,16,OBJ+64)
        # Initialize the inner object's actual state with native constructor tail.
        r,after=execute(windows,SEED_START,bytes(obj),(0,0,0),
            extra_registers={"x19":OBJ+64,"x20":seed},stop_before=SEED_END)
        if r["status"]!="reached_boundary":
            rows.append(dict(seed=hex(seed),matched_steps=0,status=r["status"]));continue
        obj=bytearray(after);matched=0;failure=None
        for bound in bounds:
            expected=ref.get_rand(bound)
            r,after=execute(windows,BOUNDED,bytes(obj),(OBJ,bound,0))
            actual_state=struct.unpack_from("<QQ",after,96)
            if r["status"]!="returned" or r["return_u32"]!=expected or actual_state!=(ref.s0,ref.s1):
                failure=dict(step=matched,bound=bound,status=r["status"],expected=expected,actual=r["return_u32"])
                break
            matched+=1;obj=bytearray(after)
        rows.append(dict(seed=hex(seed),matched_steps=matched,expected_steps=len(bounds),failure=failure))
    return rows

def main():
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rng",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path);g.add_argument("--public-pinned",action="store_true")
    a=p.parse_args()
    nso=NSO(load(a.source.resolve() if a.source else None))
    windows=checked_windows(nso,json.loads(a.rng.read_text(encoding="utf-8")))
    rows=seed_replay(windows)
    sequences=full_sequence_replay(windows,[0,1,0x12345678,MASK]) if all(r["matched"] for r in rows) else []
    result=dict(seed_tail_samples=rows,seed_tail_matches=sum(r["matched"] for r in rows),
        sequence_samples=sequences,sequence_matches=sum(r["matched_steps"] for r in sequences),
        constructor_tail_only=True,full_constructor_verified=False,full_pokemon_generator_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps(result,sort_keys=True),flush=True)
    if result["seed_tail_matches"]!=64 or result["sequence_matches"]!=256:
        raise ValueError("native seeded RNG differential failed")
if __name__=="__main__":main()
