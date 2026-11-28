"""Audit source resource tokens without pretending filename identity is native mapping."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path, PurePosixPath

def load(p):
    return json.loads(p.read_text(encoding="utf-8"))

def lines(p):
    with p.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)

def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()

def evidence(package, name):
    manifest=load(package/"manifest.json")
    p=package/"_evidence"/name
    if digest(p)!=manifest["evidence_hashes"][name]:
        raise ValueError("evidence hash mismatch: "+str(p))
    return p

def la_diff(records):
    groups={"s":{}, "l":{}}
    for r in records:
        p=PurePosixPath(r["source_path"])
        m=re.fullmatch(r"pokeicon_([sl])_(.+)\.bntx",p.name)
        if not m or m[2]=="dummy" or p.parts[:2]!=("res_pokemon","icon_pokemon_"+m[1]):
            continue
        if m[2] in groups[m[1]]:
            raise ValueError("duplicate LA source token")
        groups[m[1]][m[2]]=r
    s,l=groups["s"],groups["l"]
    return dict(small=len(s),large=len(l),shared=len(s.keys()&l.keys()),
                only_small=sorted(s.keys()-l.keys()),only_large=sorted(l.keys()-s.keys()),
                mapping_status="candidate", expected_large_for_small_only="unresolved")

def lgpe_records(records):
    return [dict(game="LGPE",usage="box_icon_candidate",resource_key=r["key"],
                 species_token=r.get("species_candidate"),form_token=r.get("form_candidate"),
                 gender_raw=r.get("gender_symbol"),variant_raw=r.get("palette_symbol"),
                 source_path=r["source"],pixel_hash=r["rgba_sha256"],
                 status="dummy" if r.get("mapping_evidence")=="PLACEHOLDER" else "candidate",
                 evidence=r.get("mapping_evidence"),native_selector=r.get("native_selector_status"))
            for r in records if r["group"]=="pokemon"]

def swsh_records(records):
    return [dict(game="SWSH",usage="box_icon_candidate",resource_key=r["asset_id"],
                 species_token=r.get("species_token"),form_token=r.get("form_token"),
                 gender_raw=r.get("gender_raw"),variant_raw=r.get("variant_raw"),
                 status="candidate",evidence=r["status"])
            for r in records if r["kind"]=="pokemon_resource_token"]

def sv_records(records):
    out=[]
    for r in records:
        path=r["source_path"]
        # Keep raw tuple, not a claimed national ID or verified shiny flag.
        m=re.search(r"(pm\d+)_([0-9]+)_([0-9]+)",path,re.I)
        out.append(dict(game="SV",usage="pokemon_icon_candidate",
                        resource_key=r["output_path"],source_path=path,
                        species_token=m[1] if m else None,form_token=m[2] if m else None,
                        variant_raw=m[3] if m else None,texture_name=r.get("name"),
                        status="candidate" if m else "unresolved",evidence=r["status"]))
    return out

def audit(root,out):
    out.mkdir(parents=True,exist_ok=False)
    lg=root/"LGPE/1.0.2/core"
    sw=root/"SWSH/1.3.2/core"
    sv=root/"SV/4.0.0/pokemon"
    la=root/"LA/1.1.1/business-images"
    a=load(la/"manifest.json")
    if digest(la/"source-audit.json")!=a["audit_sha256"]:
        raise ValueError("LA source audit drift")
    raw=load(la/"source-audit.json")
    l=la_diff(raw)
    records=lgpe_records(load(evidence(lg,"1-core-icon-database.json"))["records"])
    records+=swsh_records(lines(evidence(sw,"2-semantic_links.jsonl")))
    records+=sv_records(lines(evidence(sv,"1-textures.jsonl")))
    for r in raw:
        path=r["source_path"]
        if not path.startswith("res_pokemon/"):
            continue
        name=PurePosixPath(path).stem
        m=re.fullmatch(r"pokeicon_([sl])_(.+)",name)
        if not m: continue
        records.append(dict(game="LA",usage="small_icon_candidate" if m[1]=="s" else "large_icon_candidate",
                            resource_key=m[2],source_path=path,status="dummy" if m[2]=="dummy" else "candidate",
                            evidence="native_source_inventory"))
    summary={}
    for game in ("LGPE","SWSH","SV","LA"):
        rr=[r for r in records if r["game"]==game]
        if not rr: raise ValueError("empty game evidence "+game)
        summary[game]=dict(records=len(rr),statuses=dict(Counter(r["status"] for r in rr)),
                           expected_logical_resources=None,verified_native_mappings=0,
                           coverage_ratio=None,coverage_status="native_selector_unresolved")
    fields=sorted(set().union(*(r.keys() for r in records)))
    with (out/"resource-candidates.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(records)
    for filename,obj in [("coverage-summary.json",summary),("la-size-diff.json",l)]:
        (out/filename).write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8")
    return summary

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--assets",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(audit(a.assets,a.out),indent=2))

if __name__=="__main__": main()
