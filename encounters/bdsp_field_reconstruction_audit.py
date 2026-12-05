"""BDSP field reconstruction candidates, with explicit reference audit, not runtime legality."""
import argparse
from collections import Counter,defaultdict
from itertools import permutations,combinations
import json
from pathlib import Path
import sqlite3
from bdsp_field_database import download_reference,stable_unique,METHODS
from bdsp_unity_locator import HERE

def triple(row):
    return row["monsNo"],row["minlv"],row["maxlv"]

def native_slots(row,fields,dedup=True):
    result=[triple(s) for f in fields for s in row[f] if s["monsNo"]>0]
    return stable_unique(result) if dedup else result

def ref_slots(area):
    return [(s["species"],s["level_min"],s["level_max"]) for s in area["slots"]]

def full_slots(area):
    return [(s["species"],s["form"],s["level_min"],s["level_max"]) for s in area["slots"]]

def positive_unique(values):
    return stable_unique(v for v in values if v>0)

def ground_policies():
    # Ground first; enumerate all ordered subsets of the four non-GBA replacement arrays.
    fields=("day","night","tairyo","swayGrass")
    return [("ground_mons",)+p for n in range(5) for p in permutations(fields,n)]

def audit_edition(data,master,ref):
    native=defaultdict(list)
    for r in data["table"]:
        native[r["zoneID"]].append(r)
    refs=defaultdict(list)
    for a in ref["areas"]:
        refs[a["location"],a["slot_type"]].append(a)
    aquatic=Counter()
    aquatic_exceptions=[]
    ground=Counter()
    policy_hits=Counter()
    ground_unmatched=[]
    special={}
    zui={r["zoneID"]:r["form"] for r in data["zui"]}
    unown=[]
    for (loc,t),areas in refs.items():
        if t in METHODS:
            for i,a in enumerate(areas):
                target=full_slots(a)
                matches=any([(s,0,lo,hi) for s,lo,hi in native_slots(r,(METHODS[t],))]==target for r in native[loc])
                aquatic["groups"]+=1
                aquatic["slots"]+=len(target)
                if matches:
                    aquatic["exact_groups"]+=1
                    aquatic["exact_slots"]+=len(target)
                else:
                    aquatic_exceptions.append(dict(zone=loc,slot_type=t,group=i,slots=len(target),species=sorted({s[0] for s in target})))
        if t!=1:
            continue
        for i,a in enumerate(areas):
            if loc in range(219,225) or loc==297:
                if i>0:
                    continue
            target=stable_unique(ref_slots(a))
            ground["groups"]+=1
            hits=[]
            for policy in ground_policies():
                if any(native_slots(r,policy)==target for r in native[loc]):
                    hits.append(policy)
                    policy_hits["+".join(policy)]+=1
            if hits:
                ground["exact_collapsed_order"]+=1
            else:
                ground_unmatched.append(dict(zone=loc,group=i,slots=len(a["slots"])))
            if loc in zui:
                target_full=full_slots(a)
                forms=zui[loc]
                hypotheses={"positive_indices":[j for j,v in enumerate(forms) if v>0],
                            "nonzero_indices":[j for j,v in enumerate(forms) if v!=0]}
                results=[]
                for r in native[loc]:
                    raw=native_slots(r,("ground_mons",),False)
                    for mode,fs in hypotheses.items():
                        for order in ("form_first","slot_first"):
                            if order=="form_first":
                                gen=[(s,f,lo,hi) for f in fs for s,lo,hi in raw]
                            else:
                                gen=[(s,f,lo,hi) for s,lo,hi in raw for f in fs]
                            results.append(dict(mode=mode,order=order,exact=gen==target_full,
                                multiset=Counter(gen)==Counter(target_full)))
                unown.append(dict(zone=loc,form_vector_length=len(forms),form_vector_values=sorted(set(forms)),
                    reference_forms=stable_unique(s[1] for s in target_full),results=results))
    safari_species=positive_unique(r["MonsNo"] for r in data["safari"])
    garden_species=positive_unique(r["monsNo"] for r in data["urayama"])
    for loc in range(219,225):
        areas=refs[loc,1]
        if len(areas)!=2:
            raise ValueError("unexpected safari group count")
        expected=full_slots(areas[1])
        variants=[]
        for r in native[loc]:
            levels=sorted({s["maxlv"] for s in r["ground_mons"] if s["monsNo"]>0})
            if levels:
                lv=max(levels)
                gen=[(s,0,lv,lv) for s in safari_species]
                variants.append(dict(level=lv,exact=gen==expected,set_equal=set(gen)==set(expected)))
        special["safari_"+str(loc)]=dict(native_species=len(safari_species),reference_slots=len(expected),variants=variants)
    garden=refs[297,1]
    if len(garden)!=2:
        raise ValueError("unexpected garden group count")
    expected=full_slots(garden[1])
    variants=[]
    for r in native[297]:
        # Test every ordered pair of native base levels; don't infer a slot index from a single match.
        pairs=stable_unique((s["minlv"],s["maxlv"]) for s in r["ground_mons"] if s["monsNo"]>0)
        for a,b in permutations(pairs,2):
            gen=[(s,0,lo,hi) for s in garden_species for lo,hi in (a,b)]
            if set(gen)==set(expected):
                variants.append(dict(level_pairs=(a,b),exact=gen==expected))
    special["garden"]=dict(native_species=len(garden_species),reference_slots=len(expected),variants=variants)
    honey_zones={r["ZoneID"] for r in master["HoneyTreeIndex"]}
    honey_refs={loc:areas[0] for (loc,t),areas in refs.items() if t==8}
    honey_variants={}
    cols=("Normal","Rare","SuperRare")
    for order in permutations(cols):
        for layout in ("column","row"):
            values=([r[k] for k in order for r in data["mistu"]] if layout=="column"
                    else [r[k] for r in data["mistu"] for k in order])
            seq=positive_unique(values)
            candidate=[(s,0,5,15) for s in seq]
            honey_variants[layout+":"+"+".join(order)]=dict(species_count=len(seq),
                exact=sum(full_slots(a)==candidate for a in honey_refs.values()),
                set_equal=sum(set(full_slots(a))==set(candidate) for a in honey_refs.values()))
    special["honey"]=dict(native_zones=len(honey_zones),reference_zones=len(honey_refs),
        zones_equal=honey_zones==set(honey_refs),variants=honey_variants,
        level_range_evidence="reference_calibrated_5_15")
    return dict(aquatic=dict(aquatic),aquatic_exceptions=aquatic_exceptions,ground=dict(ground),
        ground_policy_hits=policy_hits.most_common(10),ground_unmatched=ground_unmatched,
        unown=unown,special=special,runtime_verified=False,pkl_generated=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--master",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    out=a.output.resolve()
    if HERE.parent in (out,*out.parents) or out.exists():
        raise ValueError("new output must be outside Hub")
    data=json.loads(a.input.read_text(encoding="utf-8"))["targets"]
    master=json.loads(a.master.read_text(encoding="utf-8"))["typed"]["HoneyTree"]["sheets"]
    report={e:audit_edition(data[name]["data"],master,download_reference(e)) for e,name in
            (("bd","FieldEncountTable_d"),("sp","FieldEncountTable_p"))}
    for e,v in report.items():
        if v["aquatic"]["groups"]!=561 or v["aquatic"]["exact_groups"]!=560:
            raise ValueError("aquatic ordered candidate coverage changed: "+e)
        if v["aquatic_exceptions"]!=[dict(zone=215,slot_type=5,group=1,slots=1,species=[349])]:
            raise ValueError("unexpected aquatic exception: "+e)
    with out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")
    for e,v in report.items():
        print(json.dumps(dict(edition=e,**{k:x for k,x in v.items() if k!="unown"},
            unown_summary=dict(zones=len(v["unown"]),exact_zones=sum(any(x["exact"] for x in r["results"]) for r in v["unown"]),
            details=[dict(zone=r["zone"],values=r["form_vector_values"],matches=[x for x in r["results"] if x["exact"]]) for r in v["unown"]])),sort_keys=True))

if __name__=="__main__":
    main()
