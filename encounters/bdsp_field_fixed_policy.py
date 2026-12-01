"""BDSP field PKL fixed candidate policy; no reference input during generation.

All constants identified as reference-calibrated, not native runtime gates.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import bdsp_pkl
from bdsp_field_reconstruction_audit import native_slots,positive_unique
from bdsp_field_database import METHODS,download_reference
from bdsp_unity_locator import HERE

GROUND=("ground_mons","tairyo","day","night","swayGrass")
UNOWN_COMMON=(0,1,2,6,7,9,10,11,12,14,15,16,18,19,20,21,22,23,24,25)
UNOWN={225:(26,27),229:(5,),231:(17,),237:(8,),238:(13,),239:(4,),240:(3,),
       **{loc:UNOWN_COMMON for loc in (227,228,230,232,233,234,235,236,241,242,243)}}
EAST={385:{422},407:{423},411:{422,423},489:{423}}
EXPECTED={"bd":(26784,"25f2c8cf7bc3ab93bce8612bfa6176ff36cb76e9",5200),
          "sp":(26780,"66cb1fc24f8eacc57e4937986e8e155a52085989",5199)}

def slot(s,f,lo,hi):
    return dict(species=s,form=f,reserved_bit10=0,level_min=lo,level_max=hi)

def area(loc,t,slots):
    return dict(location=loc,slot_type=t,reserved=0,slots=slots)

def base_areas(r,unown=UNOWN):
    loc=r["zoneID"]
    if loc in unown:
        return [area(loc,1,[slot(s,f,lo,hi) for s,lo,hi in native_slots(r,("ground_mons",),False)
                           for f in unown[loc]])]
    ground=[slot(s,int(s in EAST.get(loc,())),lo,hi) for s,lo,hi in native_slots(r,GROUND)]
    return [area(loc,1,ground)]+[area(loc,t,[slot(s,0,lo,hi) for s,lo,hi in native_slots(r,(field,))])
                                  for t,field in METHODS.items()]

def additional(loc,row,data,honey_zones):
    result=[]
    if loc in range(219,225):
        lv=max(s["maxlv"] for s in row["ground_mons"] if s["monsNo"]>0)
        result.append(area(loc,1,[slot(s,0,lv,lv) for s in positive_unique(r["MonsNo"] for r in data["safari"])]))
    if loc==297:
        levels=sorted({(s["minlv"],s["maxlv"]) for s in row["ground_mons"] if s["monsNo"]>0},reverse=True)
        # Reference-calibrated garden rule uses the highest and lowest native base levels.
        result.append(area(loc,1,[slot(s,0,*lv) for s in positive_unique(r["monsNo"] for r in data["urayama"])
                                  for lv in (levels[0],levels[-1])]))
    if loc==215:
        result.append(area(loc,5,[slot(349,0,10,20)]))
    if loc in honey_zones:
        species=positive_unique(r[k] for k in ("Normal","Rare","SuperRare") for r in data["mistu"])
        result.append(area(loc,8,[slot(s,0,5,15) for s in species]))
    return result

def native_unown_policy(data):
    # Original zui.zoneID is zero in every pinned row. Pair ordered vector
    # rows with ascending native Unown-only zone IDs; this is a calibrated
    # association, not a recovered native runtime lookup function.
    zones=sorted({r["zoneID"] for r in data["table"] if r["zoneID"]>=0
                  and {s["monsNo"] for s in r["ground_mons"] if s["monsNo"]>0}=={201}})
    vectors=data["zui"]
    if len(zones)!=18 or len(vectors)!=18:
        raise ValueError("unexpected Unown source coverage")
    result={}
    for loc,row in zip(zones,vectors):
        values=row["form"]
        if row["zoneID"]!=0 or len(values)!=28 or any(v not in (0,1) for v in values) or not any(values):
            raise ValueError("unexpected zui vector")
        result[loc]=tuple(i for i,v in enumerate(values) if v)
    return result

def generate(data,master):
    rows=defaultdict(list)
    for r in data["table"]:
        if r["zoneID"]>=0:
            rows[r["zoneID"]].append(r)
    honey_zones={r["ZoneID"] for r in master["HoneyTreeIndex"]}
    unown=native_unown_policy(data)
    zones=set(rows)|honey_zones
    areas=[]
    conflicts=[]
    for loc in sorted(zones):
        r=rows[loc][0] if rows[loc] else None
        if r is not None:
            candidates=[base_areas(x,unown) for x in rows[loc]]
            if any(x!=candidates[0] for x in candidates[1:]):
                conflicts.append(dict(zone=loc,rows=len(candidates)))
            areas.extend(candidates[0])
        areas.extend(additional(loc,r,data,honey_zones))
    return dict(schema=bdsp_pkl.SCHEMA,areas=areas),conflicts

def zui_audit(data):
    details=[]
    for r in data["zui"]:
        v=r["form"]
        masks={"positive":[i for i,x in enumerate(v) if x>0],
               "zero":[i for i,x in enumerate(v) if x==0],
               "ones":[i for i,x in enumerate(v) if x==1]}
        matches={k:[loc for loc,fs in UNOWN.items() if list(fs)==m] for k,m in masks.items()}
        details.append(dict(native_zone_id=r["zoneID"],length=len(v),values=sorted(set(v)),masks=masks,
                            calibrated_location_candidates=matches))
    return details

def check_reference(doc,ref):
    def groups(d):
        g=defaultdict(list)
        for a in d["areas"]:
            g[a["location"],a["slot_type"]].append(a)
        return g
    x,y=groups(doc),groups(ref)
    differences=[]
    matched=0
    for k in sorted(set(x)|set(y)):
        for i in range(max(len(x[k]),len(y[k]))):
            a=x[k][i] if i<len(x[k]) else None
            b=y[k][i] if i<len(y[k]) else None
            if a==b:
                matched+=1
            else:
                aa=a["slots"] if a else []
                bb=b["slots"] if b else []
                first=next((j for j,(u,v) in enumerate(zip(aa,bb)) if u!=v),min(len(aa),len(bb)))
                differences.append(dict(zone=k[0],type=k[1],ordinal=i,generated=len(aa),reference=len(bb),
                                        first_difference=first,generated_sample=aa[first:first+3],reference_sample=bb[first:first+3]))
    return dict(exact_groups=matched,generated_groups=len(doc["areas"]),reference_groups=len(ref["areas"]),
                differences=differences)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--master",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--audit-reference",action="store_true")
    a=p.parse_args()
    out=a.output.resolve()
    if HERE.parent in (out,*out.parents) or out.exists():
        raise ValueError("new output must be outside Hub")
    data=json.loads(a.input.read_text(encoding="utf-8"))["targets"]
    master=json.loads(a.master.read_text(encoding="utf-8"))["typed"]["HoneyTree"]["sheets"]
    report=dict(schema=1,reference_input_used_for_generation=False,policy_reference_calibrated=True,
                runtime_verified=False,editions={})
    for e,name in (("bd","FieldEncountTable_d"),("sp","FieldEncountTable_p")):
        d=data[name]["data"]
        doc,conflicts=generate(d,master)
        raw=bdsp_pkl.encode(doc)
        blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        count=sum(len(x["slots"]) for x in doc["areas"])
        entry=dict(bytes=len(raw),git_blob=blob,sha256=hashlib.sha256(raw).hexdigest(),
            slots=count,areas=len(doc["areas"]),target_blob_identical=(len(raw),blob,count)==EXPECTED[e],
            duplicate_zone_conflicts=conflicts,zui=zui_audit(d))
        if a.audit_reference:
            entry["comparison"]=check_reference(doc,download_reference(e))
        report["editions"][e]=entry
        print(json.dumps(dict(edition=e,**entry),sort_keys=True),flush=True)
    with out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2)
        f.write("\n")
    # Candidate mode reports mismatches; it is not a final release gate.
    print("BYTE_IDENTITY_PASS" if all(e["target_blob_identical"] for e in report["editions"].values())
          else "CANDIDATE_DIFFERENCES_REMAIN")

if __name__=="__main__":
    main()
