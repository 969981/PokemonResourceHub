"""BDSP native/reference room coverage audit. Candidate mapping, not runtime proof."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import sqlite3

def match_rooms(regions,randmark,special,pokemon,reference):
    weights={r["monsno"]:r["flagrate"] for r in pokemon}
    if len(weights)!=len(pokemon) or any(len(v)!=6 for v in weights.values()):
        raise ValueError("invalid species weight table")
    if set(reference["bd"])!=set(reference["sp"]):
        raise ValueError("edition location mismatch")
    if len({r["id"] for r in randmark})!=len(randmark):
        raise ValueError("duplicate randmark ID")
    candidates={}
    for group in randmark:
        gid,name=group["id"],group["FileName"]
        per={}
        for edition,version,rate in (("bd",2,"Dspecialrate"),("sp",3,"Pspecialrate")):
            regular={r["monsno"] for r in regions[name] if r["version"] in (1,version)
                     and any(v>0 for v in weights[r["monsno"]])}
            specials={r["monsno"] for r in special if r["id"]==gid and r["version"] in (1,version)
                      and r[rate]>0}
            per[edition]=regular|specials
        candidates[gid]=(name,per)
    rooms=[]
    for loc in sorted(reference["bd"]):
        scores=[]
        for gid,(name,per) in candidates.items():
            differences={}
            for edition in ("bd","sp"):
                ref={r[0] for r in reference[edition][loc]}
                differences[edition]=dict(native_only=sorted(per[edition]-ref),reference_only=sorted(ref-per[edition]))
            score=sum(len(v) for d in differences.values() for v in d.values())
            scores.append(dict(randmark=gid,region=name,score=score,differences=differences))
        scores.sort(key=lambda r:(r["score"],r["randmark"]))
        best=[r for r in scores if r["score"]==scores[0]["score"]]
        rooms.append(dict(location=loc,score=best[0]["score"],candidates=best,
                          next_score=next((r["score"] for r in scores if r["score"]>best[0]["score"]),None)))
    forms={}
    for edition,locations in reference.items():
        for loc,rows in locations.items():
            for species,form,lo,hi in rows:
                if form==0:
                    continue
                k=f"{species}:{form}"
                v=forms.setdefault(k,dict(counts={"bd":0,"sp":0},locations=set(),levels=set()))
                v["counts"][edition]+=1
                v["locations"].add(loc)
                v["levels"].add((lo,hi))
    for v in forms.values():
        v["locations"]=sorted(v["locations"])
        v["levels"]=sorted(v["levels"])
    return dict(rooms=rooms,forms=forms,exact_rooms=sum(r["score"]==0 for r in rooms),
                unique_exact=sum(r["score"]==0 and len(r["candidates"])==1 for r in rooms),
                unique_region_exact=sum(r["score"]==0 and len({x["region"] for x in r["candidates"]})==1 for r in rooms),
                runtime_verified=False,pkl_generated=False)

def from_db(db):
    def load(kind):
        return [(name,json.loads(raw)) for name,raw in db.execute(
            "SELECT a.name,r.properties_json FROM bdsp_ug_row r JOIN bdsp_ug_asset a ON a.id=r.asset_id "
            "JOIN source s ON s.id=a.source_id WHERE s.layer='native' AND s.game='BDSP' AND a.kind=? ORDER BY a.id,r.source_index",(kind,))]
    regions=defaultdict(list)
    for name,row in load("region"):
        regions[name].append(row)
    refs={}
    for edition in ("bd","sp"):
        refs[edition]=defaultdict(list)
        for loc,s,f,lo,hi in db.execute(
            "SELECT a.reference_location,sl.reference_species,sl.reference_form,sl.level_min,sl.level_max "
            "FROM slot sl JOIN encounter_group g ON g.id=sl.group_id JOIN area a ON a.id=g.area_id "
            "JOIN source s ON s.id=a.source_id WHERE s.layer='reference' AND s.game='BDSP' AND s.edition=? AND g.method='underground'",(edition,)):
            refs[edition][loc].append((s,f,lo,hi))
    result=match_rooms(regions,*([r for _,r in load(k)] for k in ("randmark","special","pokemon")),refs)
    zones=[r["ZoneID"] for _,r in load("position")]
    result["native_zone_ids"]=sorted(zones)
    result["zone_set_matches"]=len(zones)==len(set(zones)) and set(zones)==set(refs["bd"])
    return result

def verify(result):
    if (result["exact_rooms"],result["unique_exact"],result["unique_region_exact"])!=(75,38,75) or not result["zone_set_matches"]:
        raise ValueError("pinned room coverage changed")
    histogram=Counter(tuple(x["randmark"] for x in r["candidates"]) for r in result["rooms"])
    expected={(1,2):20,(3,):5,(11,13):4,(7,18):8,(4,):7,(5,):6,(6,):5,(8,16):5,
              (12,):3,(10,):4,(9,):4,(15,):1,(14,):1,(17,):1,(19,):1}
    if histogram!=expected:
        raise ValueError("room candidate histogram changed")
    if set(result["forms"])!={"422:1","423:1"}:
        raise ValueError("unexpected nonbase form")
    for v in result["forms"].values():
        if v["counts"]!={"bd":16,"sp":16} or v["locations"]!=[591,595,604]:
            raise ValueError("form evidence changed")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parent.parent
    out=a.output.resolve()
    if root in (out,*out.parents):
        raise ValueError("output must be outside Hub")
    if not a.db.is_file():
        raise FileNotFoundError(a.db)
    with sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True) as db:
        result=from_db(db)
    verify(result)
    with out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
        f.write("\n")
    print(json.dumps({k:result[k] for k in ("exact_rooms","unique_exact","unique_region_exact","zone_set_matches","forms")},sort_keys=True))

if __name__=="__main__":
    main()
