"""Compare native BDSP Underground configuration with pinned reference sets.

No runtime enum or capture-availability claim. No PKL generation.
"""
import argparse
from itertools import permutations
import json
from pathlib import Path
import sqlite3

def compare(region,special,pokemon,reference):
    native=region+special
    scores=[]
    for shared,bd,sp in permutations((1,2,3)):
        per={}
        for edition,v in (("bd",bd),("sp",sp)):
            candidates={r["monsno"] for r in native if r["version"] in (shared,v)}
            ref=reference[edition]
            per[edition]=dict(native_count=len(candidates),reference_count=len(ref),
                              native_only=sorted(candidates-ref),reference_only=sorted(ref-candidates))
        scores.append(dict(shared=shared,bd=bd,sp=sp,editions=per,
                           differences=sum(len(x["native_only"])+len(x["reference_only"]) for x in per.values())))
    scores.sort(key=lambda x:(x["differences"],x["shared"],x["bd"],x["sp"]))
    p={r["monsno"]:r for r in pokemon}
    if len(p)!=len(pokemon):
        raise ValueError("duplicate pokemon configuration")
    stages=[]
    exceptions=[]
    for stage in range(1,7):
        selected=[r for r in region if r["zukanflag"]==stage]
        matched=0
        for r in selected:
            weights=p[r["monsno"]]["flagrate"]
            if len(weights)!=6:
                raise ValueError("unexpected flagrate length")
            first=next((i+1 for i,v in enumerate(weights) if v>0),None)
            if first==stage:
                matched+=1
            else:
                exceptions.append(dict(region=r.get("region"),monsno=r["monsno"],version=r["version"],
                                       zukanflag=stage,first_positive=first,flagrate=weights))
        stages.append(dict(stage=stage,rows=len(selected),first_positive_matches=matched))
    if sum(x["rows"] for x in stages)!=len(region):
        raise ValueError("unexpected progression flag")
    return dict(version_hypotheses=scores,progression_stages=stages,progression_exceptions=exceptions,
                runtime_verified=False,pkl_generated=False)

def from_db(db):
    def load(kind):
        return [dict(json.loads(raw),region=name) for name,raw in db.execute(
            "SELECT a.name,r.properties_json FROM bdsp_ug_row r JOIN bdsp_ug_asset a ON a.id=r.asset_id "
            "JOIN source s ON s.id=a.source_id WHERE s.layer='native' AND s.game='BDSP' AND a.kind=? ORDER BY a.id,r.source_index",(kind,))]
    reference={}
    summaries={}
    for edition in ("bd","sp"):
        data=list(db.execute(
            "SELECT a.reference_location,g.reference_slot_type,sl.reference_species,sl.reference_form,sl.level_min,sl.level_max "
            "FROM slot sl JOIN encounter_group g ON g.id=sl.group_id JOIN area a ON a.id=g.area_id "
            "JOIN source s ON s.id=a.source_id WHERE s.layer='reference' AND s.game='BDSP' AND s.edition=? AND g.method='underground'",(edition,)))
        if not data:
            raise ValueError("missing underground reference")
        reference[edition]={r[2] for r in data}
        summaries[edition]=dict(slots=len(data),locations=sorted({r[0] for r in data}),
            types=sorted({r[1] for r in data}),levels=sorted({(r[4],r[5]) for r in data}),
            nonbase_slots=sum(r[3]!=0 for r in data))
    result=compare(load("region"),load("special"),load("pokemon"),reference)
    native_levels=sorted({(r["MinLv"],r["MaxLv"]) for r in load("level")})
    native_zones=sorted({r["ZoneID"] for r in load("position")})
    result.update(reference=summaries,native_levels=native_levels,native_zones=native_zones,
                  level_set_matches={e:s["levels"]==native_levels for e,s in summaries.items()},
                  zone_set_matches={e:s["locations"]==native_zones for e,s in summaries.items()})
    return result

def verify(report):
    scores=report["version_hypotheses"]
    best=scores[0]
    if (best["shared"],best["bd"],best["sp"])!=(1,2,3) or [x["differences"] for x in scores]!=[4,86,184,185,225,226]:
        raise ValueError("pinned version evidence changed")
    expected={"bd":(184,182),"sp":(185,183)}
    for edition,(n,r) in expected.items():
        v=best["editions"][edition]
        if (v["native_count"],v["reference_count"],v["native_only"],v["reference_only"])!=(n,r,[50,51],[]):
            raise ValueError("species coverage changed")
    if [(s["rows"],s["first_positive_matches"]) for s in report["progression_stages"]]!=[(60,60),(29,29),(25,25),(24,24),(10,10),(343,341)]:
        raise ValueError("progression correlation changed")
    if not all(report["level_set_matches"].values()):
        raise ValueError("level range evidence changed")
    if [report["reference"][e]["slots"] for e in ("bd","sp")]!=[23379,24144]:
        raise ValueError("reference slot count changed")
    if any(s["locations"]!=list(range(543,618)) or s["types"]!=[1] or s["nonbase_slots"]!=32 for s in report["reference"].values()):
        raise ValueError("reference location/type/form evidence changed")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parent.parent
    output=a.output.resolve()
    if root in (output,*output.parents):
        raise ValueError("output must be outside Hub")
    if not a.db.is_file():
        raise FileNotFoundError(a.db)
    with sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True) as db:
        report=from_db(db)
    verify(report)
    with output.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2)
        f.write("\n")
    print(json.dumps(dict(best=report["version_hypotheses"][0],stages=report["progression_stages"],
                          exceptions=report["progression_exceptions"],level_set_matches=report["level_set_matches"],
                          zone_set_matches=report["zone_set_matches"]),sort_keys=True))

if __name__=="__main__":
    main()
