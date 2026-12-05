"""Pinned LGPE appearance-table structural and personal gender correlation."""
import argparse
from collections import Counter
import json
from pathlib import Path
from lgpe_native import HERE,native,digest
from lgpe_form_audit import correlate_forms

def parse_appearance(raw):
    f=native.FlatReader(raw)
    out=[]
    for i,t in enumerate(f.vector(f.target(0),0)):
        # Observed scalar fields are 4-byte aligned; reject unknown row revisions.
        vt=t-f.read("i",t)
        vsize=f.read("H",vt)
        size=f.read("H",vt+2)
        offsets=tuple(f.read("H",vt+4+j*2) for j in range((vsize-4)//2))
        if (size,offsets) not in ((8,(0,0,4,0)),(12,(4,0,8,0)),(16,(4,8,12,0))):
            raise ValueError("unknown appearance row layout")
        out.append({"index":i,**{f"field{j}":f.scalar(t,j,"I") for j in range(4)}})
    return out

def correlate(rows, personal):
    # Match base-form candidates only; don't assert meaning of individual mask bits.
    if len(personal)%84 or len(personal)<152*84:
        raise ValueError("unexpected personal length")
    union={}
    for r in rows:
        s=r["field0"]
        if 1<=s<=151 and r["field1"]==0:
            union[s]=union.get(s,0)|r["field2"]
    result=[]
    for s in range(1,152):
        gender=personal[s*84+0x12]
        expected={0:3,254:12,255:48}.get(gender,15)
        result.append({"species_candidate":s,"personal_gender":gender,"observed_mask_union":union.get(s),"expected_class_mask":expected,"matches":union.get(s)==expected})
    return {"base_species":151,"matched":sum(r["matches"] for r in result),"gender_class_counts":dict(Counter(r["expected_class_mask"] for r in result)),"rows":result,
            "status":"base_species_gender_class_correlation_not_bit_semantics"}

def run(source, output):
    source,output=map(lambda p:Path(p).resolve(),(source,output))
    if output.exists() or HERE.parent in (output,*output.parents) or source in (output,*output.parents):
        raise ValueError("output must be new and outside input/Hub")
    m=json.loads((HERE/"manifest.json").read_text(encoding="utf-8"))
    def read(name):
        r,=[r for r in m["payload_index"] if r["game"]=="LGPE" and Path(r["path"]).name==name and r["path"].endswith(".bin")]
        p=(source/r["path"]).resolve()
        if source not in p.parents:
            raise ValueError("unsafe path")
        raw=p.read_bytes()
        if len(raw)!=r["bytes"] or digest(raw)!=r["git_blob"]:
            raise ValueError("source mismatch: "+name)
        return raw
    rows=parse_appearance(read("poke_appearance_list.bin"))
    personal=read("personal_total.bin")
    result={"schema":2,"rows":rows,"record_count":len(rows),"distinct_field0":len({r["field0"] for r in rows}),"distinct_field0_field1":len({(r["field0"],r["field1"]) for r in rows}),"field2_counts":dict(Counter(r["field2"] for r in rows)),"personal_gender_correlation":correlate(rows,personal),"personal_form_correlation":correlate_forms(rows,personal)}
    with output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
        f.write("\n")
    print("appearance rows:",len(rows),"base gender correlation:",result["personal_gender_correlation"]["matched"],"/151")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    run(a.source,a.output)
