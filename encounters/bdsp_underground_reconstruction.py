"""Reference-calibrated BDSP Underground PKL reconstruction; not independent native generation."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sqlite3
import bdsp_pkl
from bdsp_room_audit import from_db as room_audit, verify as verify_rooms

def learn_policy(reference,levels,rooms):
    indices={tuple(pair):i for i,pair in enumerate(levels)}
    if len(indices)!=len(levels):
        raise ValueError("duplicate level range")
    room_min={}
    species_min={}
    forms=defaultdict(set)
    groups=[]
    for edition,areas in reference.items():
        for loc,slots in areas.items():
            by=defaultdict(list)
            for species,form,lo,hi in slots:
                stage=indices[(lo,hi)]
                by[species,form].append(stage)
                forms[loc,species].add(form)
            if not by:
                raise ValueError("empty reference area")
            for key,stages in by.items():
                first=min(stages)
                if stages!=list(range(first,len(levels))):
                    raise ValueError("non-contiguous or unordered level suffix")
                room_min[loc]=min(room_min.get(loc,len(levels)),first)
                species_min[key]=min(species_min.get(key,len(levels)),first)
                groups.append((loc,key,first))
    if any(first!=max(room_min[loc],species_min[key]) for loc,key,first in groups):
        raise ValueError("minimum-stage factorization mismatch")
    if any(len(v)!=1 for v in forms.values()):
        raise ValueError("ambiguous form policy")
    return dict(room_min=room_min,species_min=species_min,forms={k:next(iter(v)) for k,v in forms.items()},
                candidates={r["location"]:[c["randmark"] for c in r["candidates"]] for r in rooms},
                groups=len(groups),evidence="reference_calibrated_not_native_runtime")

def expand_room(loc,gid,edition,regions,rand,special,weights,levels,policy):
    version,rate={"bd":(2,"Dspecialrate"),"sp":(3,"Pspecialrate")}[edition]
    ordinary=[r["monsno"] for r in regions[rand[gid]] if r["version"] in (1,version)
              and any(w>0 for w in weights[r["monsno"]])]
    extra=[r["monsno"] for r in special if r["id"]==gid and r["version"] in (1,version) and r[rate]>0]
    slots=[]
    for species in dict.fromkeys(ordinary+extra):
        form=policy["forms"][loc,species]
        first=max(policy["room_min"][loc],policy["species_min"][species,form])
        for lo,hi in levels[first:]:
            slots.append(dict(species=species,form=form,reserved_bit10=0,level_min=lo,level_max=hi))
    return slots

def reconstruct(edition,regions,rand,special,weights,levels,policy):
    areas=[]
    for loc,ids in sorted(policy["candidates"].items()):
        if not ids:
            raise ValueError("missing room candidate")
        trials=[expand_room(loc,gid,edition,regions,rand,special,weights,levels,policy) for gid in ids]
        if any(t!=trials[0] for t in trials[1:]):
            raise ValueError("candidate slot sequence ambiguity")
        areas.append(dict(location=loc,slot_type=1,reserved=0,slots=trials[0]))
    return dict(schema=bdsp_pkl.SCHEMA,areas=areas)

def from_db(db):
    def load(kind):
        return [(name,json.loads(raw)) for name,raw in db.execute(
            "SELECT a.name,r.properties_json FROM bdsp_ug_row r JOIN bdsp_ug_asset a ON a.id=r.asset_id "
            "JOIN source s ON s.id=a.source_id WHERE s.layer='native' AND s.game='BDSP' AND a.kind=? ORDER BY a.id,r.source_index",(kind,))]
    regions=defaultdict(list)
    for name,row in load("region"):
        regions[name].append(row)
    rand={r["id"]:r["FileName"] for _,r in load("randmark")}
    special=[r for _,r in load("special")]
    weights={r["monsno"]:r["flagrate"] for _,r in load("pokemon")}
    levels=[(r["MinLv"],r["MaxLv"]) for _,r in load("level")]
    refs={}
    expected={}
    for edition in ("bd","sp"):
        refs[edition]=defaultdict(list)
        rows=db.execute(
            "SELECT a.reference_location,sl.reference_species,sl.reference_form,sl.level_min,sl.level_max,"
            "g.reference_slot_type,g.reference_reserved,sl.reserved_bit10 "
            "FROM slot sl JOIN encounter_group g ON g.id=sl.group_id JOIN area a ON a.id=g.area_id "
            "JOIN source s ON s.id=a.source_id WHERE s.layer='reference' AND s.game='BDSP' AND s.edition=? "
            "AND g.method='underground' ORDER BY a.source_index,sl.source_index",(edition,))
        for loc,s,f,lo,hi,t,res,b in rows:
            if (t,res,b)!=(1,0,0):
                raise ValueError("unexpected reference header or reserved bit")
            refs[edition][loc].append((s,f,lo,hi))
        expected[edition],=db.execute(
            "SELECT git_blob,bytes,sha256 FROM source WHERE layer='reference' AND game='BDSP' AND edition=? AND path LIKE '%_underground.pkl'",(edition,))
    audit=room_audit(db)
    verify_rooms(audit)
    policy=learn_policy(refs,levels,audit["rooms"])
    outputs={}
    report=dict(schema=1,evidence=policy["evidence"],groups=policy["groups"],runtime_verified=False,
                independent_native_generation=False,editions={})
    for edition in ("bd","sp"):
        doc=reconstruct(edition,regions,rand,special,weights,levels,policy)
        for area in doc["areas"]:
            actual=[(s["species"],s["form"],s["level_min"],s["level_max"]) for s in area["slots"]]
            if actual!=refs[edition][area["location"]]:
                raise ValueError("ordered slot mismatch")
        raw=bdsp_pkl.encode(doc)
        blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        sha=hashlib.sha256(raw).hexdigest()
        if (blob,len(raw),sha)!=tuple(expected[edition]):
            raise ValueError("reference byte identity mismatch")
        outputs[edition]=raw
        report["editions"][edition]=dict(areas=len(doc["areas"]),slots=sum(len(a["slots"]) for a in doc["areas"]),
                                          bytes=len(raw),git_blob=blob,sha256=sha,byte_identical=True)
    if report["groups"]!=6735 or [report["editions"][e]["slots"] for e in ("bd","sp")]!=[23379,24144]:
        raise ValueError("pinned count mismatch")
    return report,outputs

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True,help="new local report file")
    a=p.parse_args()
    root=Path(__file__).resolve().parent.parent
    out=a.output.resolve()
    if root in (out,*out.parents):
        raise ValueError("output must be outside Hub")
    if not a.db.is_file():
        raise FileNotFoundError(a.db)
    with sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True) as db:
        report,_=from_db(db)
    with out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2)
        f.write("\n")
    print(json.dumps(report,sort_keys=True))

if __name__=="__main__":
    main()
