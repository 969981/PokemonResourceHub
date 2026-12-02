"""Compare compiled pinned PKHeX RNG output with the native-evidenced Python model."""
import argparse
import json
from pathlib import Path
from bdsp_native_seeded_rng import NativeSeededRng

def compare(vectors):
    if len(vectors)!=32 or len({v["seed"] for v in vectors})!=32:
        raise ValueError("expected 32 distinct compiled seed vectors")
    failures=[];seed_matches=0;step_matches=0
    bounds=(0,0,6,32,2,253,25,129,128,1,0xffffffff,0x80000001)
    for row in vectors:
        seed=int(row["seed"],16);rng=NativeSeededRng(seed)
        initial=[f"{v:016x}" for v in (rng.s0,rng.s1)]
        if row["initial"]==initial:seed_matches+=1
        else:failures.append(dict(seed=row["seed"],stage="initial",expected=initial,actual=row["initial"]))
        if len(row["steps"])!=64:raise ValueError("missing steps")
        for i,step in enumerate(row["steps"]):
            bound=bounds[i%len(bounds)]
            if step["bound"]!=bound:raise ValueError("unexpected bound")
            value=rng.get_rand(bound) if bound else rng.next_uint()
            state=[f"{v:016x}" for v in (rng.s0,rng.s1)]
            if step["value"]==value and step["state"]==state:step_matches+=1
            else:failures.append(dict(seed=row["seed"],step=i,expected=dict(value=value,state=state),actual=step))
    return dict(seed_matches=seed_matches,seed_expected=32,step_matches=step_matches,step_expected=2048,
        failures=failures,pkhex_commit="a5311f9f55a84376fd2e2499b25d9fb9640d9f2d",
        native_model_comparison=True,roaming_caller_verified=False,full_generator_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    report=compare(json.loads(a.input.read_text(encoding="utf-8")))
    with a.output.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps(report,sort_keys=True),flush=True)
    if report["failures"]:raise ValueError("compiled PKHeX RNG differential mismatch")
if __name__=="__main__":main()
