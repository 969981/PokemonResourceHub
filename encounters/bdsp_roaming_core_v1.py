"""BDSP roaming encounter reference API, version 1.

Composes original segmented evidence; does not generate save files or certify
capture lifecycle legality. Ordinary roaming only, fixed species and form.
"""
from dataclasses import dataclass
from bdsp_native_seeded_rng import NativeSeededRng
from bdsp_native_generator_core import generate_prefix
from bdsp_native_generator_tail import PersonalTraits,resolve_personal_traits,generate_tail
from bdsp_native_rare_type_replay import preserve_type,rare_type
from bdsp_native_identity_replay import shiny_xor
from bdsp_native_pid_replay import PID_RANDOM

TRAITS={481:PersonalTraits(1,255,140,(26,26,26)),
        488:PersonalTraits(1,254,100,(26,26,26))}
DISPATCH={256:([129,128],0)}

@dataclass(frozen=True)
class RoamingInput:
    species:int
    seed:int
    nature:int=-1
    def __post_init__(self):
        if type(self.species) is not int or self.species not in TRAITS:
            raise ValueError("BDSP roaming species must be 481 or 488")
        if type(self.seed) is not int or not 0<=self.seed<=0xffffffff:
            raise ValueError("seed must be UInt32")
        if type(self.nature) is not int or not -1<=self.nature<=24:
            raise ValueError("nature must be -1 or 0..24")

def reconstruct(request,*,personal=None):
    canonical=TRAITS[request.species]
    if personal is not None and personal!=canonical:
        raise ValueError("original roaming PersonalData mismatch")
    rng=NativeSeededRng(request.seed)
    prefix=generate_prefix(rng,ec=request.seed,tid=0xffffffffffffffff,
        pid=PID_RANDOM,retries=1,level=50,guarantees=3,iv=[-1]*6,ability=255)
    middle=resolve_personal_traits(rng,form=0,sex=255,friendship=65535,
        ability=prefix["ability"],personal=canonical)
    tail=generate_tail(rng,nature=request.nature,friendship=middle["friendship"],
        height=256,weight=256,dispatch=DISPATCH)
    return dict(species=request.species,form=0,sex=middle["sex"],
        ability_id=middle["ability_id"],prefix={k:v for k,v in prefix.items() if k!="duplicate_draws"},
        tail=tail,provenance="native_segmented_reference",
        full_generator_verified=False)

def capture_reference(request,trainer_id):
    """Ordinary PKHeX-compatible PID reference; not native capture certification."""
    if type(trainer_id) is not int or not 0<=trainer_id<=0xffffffff:
        raise ValueError("trainer_id must be UInt32")
    result=reconstruct(request);p=result["prefix"]
    pid=preserve_type(p["tid"],p["pid"],trainer_id)
    return result|dict(trainer_id=trainer_id,capture_pid=pid,
        rare_type=rare_type(shiny_xor(trainer_id,pid)),
        pkhex_seed_excluded=request.seed==0x7fffffff,
        native_capture_runtime_verified=False,pb8_legality_verified=False)

def verify_native_matrix(report):
    if not (report["fixed_roaming"] and report["sqlite_readback_verified"]
        and report["source_rows_verified"] and report["matched"]==report["expected"]==416):
        raise ValueError("unaccepted native matrix")
    seen=set()
    for row in report["samples"]:
        req=RoamingInput(row["species"],int(row["seed"],16),row["nature_input"])
        key=(req.species,req.seed,req.nature)
        if key in seen or not row["matched"]:raise ValueError("duplicate or failed vector")
        seen.add(key)
        values=row["provenance"]["values"]
        if row["provenance"]["source"]["git_blob"]!="edd98fb2f0d84d2b76de0ab0fbdf7da809708871":
            raise ValueError("source blob mismatch")
        personal=PersonalTraits(values["form_max"],values["sex"],values["initial_friendship"],
            tuple(values["tokusei"+str(i)] for i in (1,2,3)))
        result=reconstruct(req,personal=personal)
        if any(result[k]!=row[k] for k in ("species","sex","ability_id","prefix","tail")):
            raise ValueError("reference mismatch: "+repr(key))
    if len(seen)!=416:raise ValueError("matrix coverage")
    return dict(matched=len(seen),expected=416,source_rows_verified=True,
        native_capture_runtime_verified=False,pb8_legality_verified=False)

if __name__=="__main__":
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--matrix",type=Path,required=True);a=p.parse_args()
    print(json.dumps(verify_native_matrix(json.loads(a.matrix.read_text())),sort_keys=True))
