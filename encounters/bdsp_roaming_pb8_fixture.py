"""Export synthetic consumer vectors only from an accepted native matrix."""
import argparse
import json
from pathlib import Path
from bdsp_roaming_core_v1 import RoamingInput, capture_reference, verify_native_matrix

def build(report):
    verify_native_matrix(report)
    result=[]
    for row in report["samples"]:
        request=RoamingInput(row["species"],int(row["seed"],16),row["nature_input"])
        # Both a stable trainer and a trainer chosen to exercise a square-xor
        # collision with the raw PID. These are synthetic test identities.
        raw_pid=row["prefix"]["pid"]
        trainer_id=(raw_pid>>16)^(raw_pid&65535)
        for tid in (0x12345678,trainer_id):
            r=capture_reference(request,tid)
            if r["pkhex_seed_excluded"]:raise ValueError("excluded PKHeX seed in matrix")
            result.append(dict(species=request.species,seed=request.seed,nature_input=request.nature,
                trainer_id=tid,pid=r["capture_pid"],iv=r["prefix"]["iv"],
                ability_index=r["prefix"]["ability"],ability_id=r["ability_id"],gender=r["sex"],
                nature=r["tail"]["nature"],friendship=r["tail"]["friendship"],
                height=r["tail"]["height"],weight=r["tail"]["weight"],rare_type=r["rare_type"]))
    if len(result)!=832:raise ValueError("fixture coverage")
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--matrix",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    rows=build(json.loads(a.matrix.read_text(encoding="utf-8")))
    with a.output.open("x",encoding="utf-8") as f:json.dump(rows,f)
    print(json.dumps(dict(vectors=len(rows),native_capture_verified=False)))
