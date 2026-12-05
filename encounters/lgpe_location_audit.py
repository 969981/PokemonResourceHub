"""Native debug area/zone decoder and evidence-only PKHeX location audit."""
import argparse
import json
from pathlib import Path
import re
from lgpe_native import HERE, native, digest
from lgpe_zone_crosswalk import join
import lgpe_pkl
from lgpe_difference_audit import detail
from lgpe_special_spawn_audit import profile

TEXT_BLOB = "fcc53b900833a3ccbe8b9a1e2015b4732e083da5"
REF_BLOBS = {"p":"f3b8995289a4c7b8b365c5d8b7b9f599fd55304e","e":"1100bf54b859a2e0555087194708ceac27348130"}

def parse_debug(raw):
    f = native.FlatReader(raw)
    def string(t,i):
        p = f.field(t,i)
        if p is None:
            raise ValueError("missing string")
        q = f.target(p)
        n = f.read("I",q)
        if q+4+n >= len(raw) or raw[q+4+n] != 0:
            raise ValueError("bad string bounds")
        return raw[q+4:q+4+n].decode("utf-8")
    rows = {}
    areas = f.vector(f.target(0),0)
    for area in areas:
        name = string(area,0)
        for z in f.vector(area,1):
            h = f.scalar(z,0,"Q")
            if h in rows:
                raise ValueError("duplicate debug ZoneID")
            rows[h] = {"area":name,"description":string(z,1),
                       "field2":f.scalar(z,2,"f"),"field3":f.scalar(z,3,"f"),"field4":f.scalar(z,4,"f")}
    return len(areas),rows

def normalize(s):
    s = re.sub(r" \([^)]*\)( After)?$","",s.strip())
    return s.replace("Seafoam Isl","Seafoam Islands") if s=="Seafoam Isl" else s.replace("Pokémon","Pokemon").replace("’","'")

def candidates(zone_rows, debug, locations):
    index = {}
    for i,label in enumerate(locations):
        index.setdefault(normalize(label),[]).append(i)
    out = []
    for z in zone_rows:
        h = int(z["zone_id_hex"],16)
        d = debug[h]
        en = d["description"].rsplit("/",1)[-1]
        hits = index.get(normalize(en),[])
        if len(hits) != 1:
            raise ValueError("ambiguous or missing location label: "+en)
        out.append({**z,**d,"pkhex_location_candidate":hits[0],"status":"unique_name_candidate_not_runtime_verified"})
    return out

def audit(tables, mapping, reference):
    groups = {}
    for t,row in zip(tables,mapping,strict=True):
        loc = row["pkhex_location_candidate"]
        slots = groups.setdefault(loc,set())
        for medium in ("Ground","Water","Sky"):
            for slot in t[medium+"Table"]:
                if slot["Species"]>0 and slot["Probability"]>0:
                    slots.add(slot["Species"])
    direct, expanded = {},{}
    edges=[]
    for a in reference["areas"]:
        loc = a["location"]
        own = direct.setdefault(loc,set())
        for s in a["slots"]:
            sp=s["species"]
            own.add(sp)
            expanded.setdefault(loc,set()).add(sp)
            for bit,k in ((1,"to_area1"),(2,"to_area2")):
                to=a[k]
                if to and s["crossover_flags"] & bit:
                    expanded.setdefault(to,set()).add(sp)
        for bit,k in ((1,"to_area1"),(2,"to_area2")):
            if a[k]:
                edges.append({"from":loc,"to":a[k],"flagged_slots":sum(bool(s["crossover_flags"]&bit) for s in a["slots"])})
    def compare(ref):
        return {"native_pairs":sum(len(v) for v in groups.values()),
                "matched_pairs":sum(len(v & ref.get(k,set())) for k,v in groups.items()),
                "native_only_pairs":sum(len(v-ref.get(k,set())) for k,v in groups.items()),
                "reference_only_pairs":sum(len(v-groups.get(k,set())) for k,v in ref.items()),
                "native_only_locations":sorted(set(groups)-set(ref)),
                "reference_only_locations":sorted(set(ref)-set(groups))}
    return {"candidate_locations":len(groups),"direct_reference_locations":len(direct),
            "direct":compare(direct),"crossover_expanded":compare(expanded),"reference_crossover_edges":edges}

def run(source,pkhex,output):
    source,pkhex,output=map(lambda p:Path(p).resolve(),(source,pkhex,output))
    if output.exists() or HERE.parent in (output,*output.parents) or any(r in (output,*output.parents) for r in (source,pkhex)):
        raise ValueError("output must be new and outside input/Hub")
    m=json.loads((HERE/"manifest.json").read_text(encoding="utf-8"))
    def read(name,kind):
        r,=[r for r in m["payload_index"] if r["game"]=="LGPE" and r["kind"]==kind and Path(r["path"]).name==name]
        p=(source/r["path"]).resolve()
        if source not in p.parents:
            raise ValueError("unsafe path")
        raw=p.read_bytes()
        if len(raw)!=r["bytes"] or digest(raw)!=r["git_blob"]:
            raise ValueError("source mismatch: "+name)
        return raw
    text=(pkhex/"PKHeX.Core/Resources/text/locations/gen7/text_gg_00000_en.txt").read_bytes()
    if digest(text)!=TEXT_BLOB:
        raise ValueError("wrong PKHeX text blob")
    count,debug=parse_debug(read("area_zone_name_table.bin","native_area_debug_index"))
    zone=native.tbl_labels(read("ZoneNameHashTable.tbl","native_zone_index"))
    out={"schema":3,"debug_areas":count,"debug_zones":len(debug),"editions":{}}
    for e,v in (("p","gp"),("e","ge")):
        raw=read("encount_data_"+e+".bin","native")
        doc=native.encounters(raw)
        rows=candidates(join(zone,doc),debug,text.decode("utf-8-sig").splitlines())
        ref=(pkhex/f"PKHeX.Core/Resources/legality/wild/Gen7/encounter_{v}.pkl").read_bytes()
        if digest(ref)!=REF_BLOBS[e]:
            raise ValueError("wrong PKHeX reference blob")
        reference=lgpe_pkl.decode(ref)
        out["editions"][e]={"mapping":rows,"audit":audit(doc["tables"],rows,reference),
                            "difference_detail":detail(doc["tables"],rows,reference),
                            "special_spawn_profile":profile(doc["tables"],rows,reference)}
    with output.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,ensure_ascii=False)
        f.write("\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True,type=Path)
    p.add_argument("--pkhex",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    run(a.source,a.pkhex,a.output)
