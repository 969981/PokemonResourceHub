"""Exact conditional roaming transition matrix under Unity integer Range contract.

No engine RNG state, trigger frequency or actual runtime sampling is claimed.
"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import sqlite3
from bdsp_roaming_zone_graph_core import RoamingZoneGraphCore

def verify_range_identity(report):
    r=report["random_common_entry"]
    if r["rva"]!=40452576 or r["sha256"]!="4108cf3b4ed3a65fa89956e4419cc7234d8afac4f26d1a275a398fe2408fba58" or not r["exact_metadata_identity_verified"]:
        raise ValueError("Unity Range identity drift")
    module,=r["module_candidates"]
    alias,=module["exact_entry_aliases"]
    if (module["method_count"],alias["index"],alias["token"],alias["namespace"],alias["type_name"],alias["name"])!=(2386,11843,100664496,"UnityEngine","Random","Range"):
        raise ValueError("Unity Range metadata drift")
    ops={i["site"]:(i["operation"],i["operands"]) for i in r["operands"]}
    for site,expected in {40452600:("mov","w19, w1"),40452604:("mov","w20, w0"),
        40452632:("mov","w0, w20"),40452636:("mov","w1, w19"),40452652:("br","x2")}.items():
        if ops.get(site)!=expected:raise ValueError("Unity Range integer forwarding drift")

def transition_matrix(rows):
    n=len(rows)
    if n<2:raise ValueError("at least two nodes")
    ids=[r.zone_id for r in rows]
    if len(set(ids))!=n:raise ValueError("duplicate zone")
    result=[]
    for i,row in enumerate(rows):
        if not row.neighbors or len(set(row.neighbors))!=len(row.neighbors) or any(z not in ids or z==row.zone_id for z in row.neighbors):
            raise ValueError("invalid adjacency")
        p=[Fraction(1,16*(n-1)) if i!=j else Fraction(0) for j in range(n)]
        for z in row.neighbors:p[ids.index(z)]+=Fraction(15,16*len(row.neighbors))
        if sum(p)!=1 or p[i]!=0:raise ValueError("probability invariant")
        result.append(p)
    return ids,result

def verify_enumeration(core,edition,ids,matrix):
    rows=core.zone_rows(edition);n=len(rows);matched=0
    for i,row in enumerate(rows):
        p=[Fraction(0) for _ in rows]
        for offset in range(1,n):
            j=core.next_row(edition,i,1,branch_roll=0,random_offset=offset)
            p[j]+=Fraction(1,16*(n-1));matched+=1
        for roll in range(1,16):
            for neighbor_index in range(len(row.neighbors)):
                j=core.next_row(edition,i,1,branch_roll=roll,neighbor_index=neighbor_index)
                p[j]+=Fraction(1,16*len(row.neighbors));matched+=1
        if p!=matrix[i]:raise ValueError("movement enumeration mismatch")
    return matched

def build(db,report):
    verify_range_identity(report)
    core=RoamingZoneGraphCore(db)
    out={};checks=0
    for edition in ("bd","sp"):
        ids,matrix=transition_matrix(core.zone_rows(edition))
        if len(ids)!=29:raise ValueError("node count drift")
        checks+=verify_enumeration(core,edition,ids,matrix)
        out[edition]=dict(zone_ids=ids,matrix=[[str(p) for p in row] for row in matrix])
    if checks!=3904 or out["bd"]!=out["sp"]:raise ValueError("edition or enumeration coverage")
    return dict(editions=out,entries=1682,row_sums_verified=58,
        enumeration_matches=checks,nonlocal_probability="1/448",
        range_contract="integer lower inclusive upper exclusive",
        contract_source="https://docs.unity.cn/2018.4/Documentation/ScriptReference/Random.Range.html",
        uniform_conditional_model=True,native_rng_state_verified=False,
        runtime_sampling_verified=False,complete_encounter_probability_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True);p.add_argument("--save",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    with sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True) as db:
        report=build(db,json.loads(a.save.read_text(encoding="utf-8")))
    with a.output.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k!="editions"},sort_keys=True))
if __name__=="__main__":main()
