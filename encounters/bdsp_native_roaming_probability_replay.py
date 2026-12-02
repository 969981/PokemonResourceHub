"""Native roaming encounter gate and two-candidate selector replay.

Input RNG values and candidate flags are synthetic boundary inputs. The
RandomGroupWork generator and complete encounter probability are not modeled.
"""
import argparse
import hashlib
import json
import math
import struct
from pathlib import Path
from bdsp_native_rng_replay import OBJ,execute

ROOT=26952960
HASH="60bbde0a2ae83bd5544b210ef8b81cd70c297cf9e86d3883e7cc0b8863ee3710"
GATE=26953424
PASS=26953440
REJECT=26953620
SELECT=26953456
EXIT=26953624

def passes_gate(rate,roll):
    if not math.isfinite(rate) or type(roll) is not int or not -2**31<=roll<2**31:
        raise ValueError("finite rate and signed int32 roll required")
    rate=struct.unpack("<f",struct.pack("<f",rate))[0]
    roll=struct.unpack("<f",struct.pack("<f",roll))[0]
    return roll>=rate

def select_candidate(flags,first):
    if len(flags)!=2 or any(type(x) is not bool for x in flags) or first not in (0,1):
        raise ValueError("two boolean flags and start index 0 or 1 required")
    if flags[first]:return first
    if flags[1-first]:return 1-first
    return -1

def replay(windows):
    gates=[]
    for rate in (0.,30.,50.,50.5,100.):
        for roll in range(101):
            obj=bytearray(64)
            struct.pack_into("<f",obj,16,rate)
            r,_=execute(windows,GATE,bytes(obj),(OBJ,0,0),
                extra_registers={"x20":roll},stop_before=(PASS,REJECT))
            expected=PASS if passes_gate(rate,roll) else REJECT
            gates.append(dict(rate=rate,roll=roll,expected=expected,
                actual=r["boundary_rva"],status=r["status"],
                matched=r["status"]=="reached_boundary" and r["boundary_rva"]==expected))
    candidates=[]
    for a in (False,True):
        for b in (False,True):
            for first in (0,1):
                obj=bytearray(64)
                struct.pack_into("<I",obj,24,2)
                obj[32:34]=bytes((a,b))
                r,_=execute(windows,SELECT,bytes(obj),(first,0,0),
                    extra_registers={"x19":OBJ},stop_before=EXIT)
                expected=select_candidate((a,b),first)
                actual=struct.unpack("<i",struct.pack("<I",r["return_u32"]))[0]
                candidates.append(dict(flags=[a,b],first=first,expected=expected,actual=actual,
                    status=r["status"],matched=r["status"]=="reached_boundary"
                    and r["boundary_rva"]==EXIT and actual==expected))
    return gates,candidates

def main():
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path)
    p.add_argument("--save",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    save=json.loads(a.save.read_text(encoding="utf-8"))
    w,=[w for w in save["windows"] if w["rva"]==ROOT]
    nso=NSO(load(a.source.resolve() if a.source else None))
    code=nso.read(ROOT,w["window_bytes"])
    if len(code)!=704 or w["sha256"]!=HASH or hashlib.sha256(code).hexdigest()!=HASH:
        raise ValueError("original encounter gate identity")
    calls={r["site"]:r["target"] for r in w["direct_calls"]}
    if any(calls.get(k)!=v for k,v in {26953360:26840240,26953420:24988272,26953452:26866704}.items()):
        raise ValueError("original RNG / configuration call drift")
    gates,candidates=replay({ROOT:code})
    report=dict(gate_samples=gates,candidate_samples=candidates,
        gate_expected=505,gate_matches=sum(r["matched"] for r in gates),
        candidate_expected=8,candidate_matches=sum(r["matched"] for r in candidates),
        synthetic_rng_inputs=True,random_value_interval_verified=False,
        complete_encounter_probability_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in report.items() if k not in ("gate_samples","candidate_samples")}|
        {"failures":[r for r in gates+candidates if not r["matched"]][:5]},sort_keys=True),flush=True)
    if report["gate_matches"]!=505 or report["candidate_matches"]!=8:
        raise ValueError("original encounter gate/selector differential")
if __name__=="__main__":main()
