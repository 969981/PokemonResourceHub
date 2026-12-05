"""Independent pinned BDSP/PKHeX PersonalTable comparison.

Native serialized record IDs and explicit species are checked before comparing.
PKHeX form index is a compatibility reference, not native GetDataID proof.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import struct
import urllib.request
from bdsp_personal_accessor_audit import read_rows,SOURCE

PK_REPO="kwsch/PKHeX"
PK_PIN="a5311f9f55a84376fd2e2499b25d9fb9640d9f2d"
PK_PATH="PKHeX.Core/Resources/byte/personal/personal_bdsp"
PK_BLOB="25e7ec955631e1378f5bebdb520f1bd0da59f14e"
ROW_SIZE=68
COUNT=560
# Offsets from pinned PersonalInfo8BDSP.cs, blob 78ade0e88701d8ab93529d19072146492a32c922.
# Candidate semantic equivalences are reported, not assumed to match.
FIELD_MAP={
    "basic_hp":(0,1),"basic_atk":(1,1),"basic_def":(2,1),
    "basic_agi":(3,1),"basic_spatk":(4,1),"basic_spdef":(5,1),
    "type1":(6,1),"type2":(7,1),"get_rate":(8,1),
    "sex":(18,1),"initial_friendship":(20,1),
    "egg_group1":(22,1),"egg_group2":(23,1),
    "tokusei1":(24,2),"tokusei2":(26,2),"tokusei3":(28,2),
    "form_index":(30,2),"form_max":(32,1),
    "height":(36,2),"weight":(38,2),
}
TARGET_FIELDS=("sex","initial_friendship","tokusei1","tokusei2","tokusei3","form_index","form_max")

def load_pk(path=None):
    if path is None:
        url=f"https://raw.githubusercontent.com/{PK_REPO}/{PK_PIN}/{PK_PATH}"
        with urllib.request.urlopen(url,timeout=90) as f:raw=f.read(COUNT*ROW_SIZE+1)
    else:raw=path.read_bytes()
    if len(raw)!=COUNT*ROW_SIZE or hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=PK_BLOB:
        raise ValueError("PKHeX source identity mismatch")
    return raw

def decode_pk(raw):
    if len(raw)!=COUNT*ROW_SIZE:raise ValueError("PKHeX row count")
    result=[]
    for i in range(COUNT):
        row=raw[i*ROW_SIZE:(i+1)*ROW_SIZE]
        result.append(dict(index=i,monsno=struct.unpack_from("<H",row,60)[0],
            **{k:int.from_bytes(row[o:o+w],"little") for k,(o,w) in FIELD_MAP.items()}))
    return result

def compare(native,pk):
    if len(native)!=COUNT or len(pk)!=COUNT:raise ValueError("source row count")
    ids=Counter(r["id"] for r in native)
    rows=[];unresolved=[];matches=Counter();mismatches=Counter()
    for ordinal,r in enumerate(native):
        index=r["id"]
        if type(index) is not int or not 0<=index<COUNT or ids[index]!=1 or r["monsno"]!=pk[index]["monsno"]:
            unresolved.append(dict(ordinal=ordinal,id=index,monsno=r["monsno"],reason="ambiguous/out-of-range ID or explicit species mismatch"))
            continue
        values=pk[index];diff=[]
        for field in FIELD_MAP:
            if r[field]==values[field]:matches[field]+=1
            else:
                mismatches[field]+=1
                diff.append(dict(field=field,native=r[field],pkhex=values[field]))
        rows.append(dict(ordinal=ordinal,id=index,monsno=r["monsno"],differences=diff))
    targets=[]
    for species in (481,488):
        candidates=[r for r in rows if r["monsno"]==species]
        if len(candidates)!=1:raise ValueError("ambiguous target")
        row=candidates[0]
        if any(d["field"] in TARGET_FIELDS for d in row["differences"]):raise ValueError("roaming target trait mismatch")
        targets.append(dict(species=species,id=row["id"],matched_target_fields=len(TARGET_FIELDS)))
    return dict(rows=rows,unresolved=unresolved,aligned=len(rows),
        identical_rows=sum(not r["differences"] for r in rows),
        fields={k:dict(matches=matches[k],differences=mismatches[k]) for k in FIELD_MAP},
        target_species=targets,runtime_data_id_verified=False,full_generator_verified=False)

def form_candidates(native,pk):
    """Check the pinned PKHeX FormIndex rule against explicit native species IDs."""
    by_id={}
    for r in native:by_id.setdefault(r["id"],[]).append(r)
    out=[]
    for species in range(1,494):
        base=pk[species]
        if base["monsno"]!=species:continue
        for form in range(1,base["form_max"]):
            i=base["form_index"]+form-1 if base["form_index"]>0 else species
            candidates=by_id.get(i,[])
            out.append(dict(species=species,form=form,pkhex_index=i,
                pkhex_species_match=0<=i<COUNT and pk[i]["monsno"]==species,
                native_species_match=len(candidates)==1 and candidates[0]["monsno"]==species,
                native_runtime_verified=False))
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path);p.add_argument("--pkhex",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();root=a.source.resolve() if a.source else None
    native,identity=read_rows(root)["PersonalTable"];raw=load_pk(a.pkhex);pk=decode_pk(raw)
    result=compare(native,pk);forms=form_candidates(native,pk)
    result.update(native_source=SOURCE,native_object=identity,
        pkhex_source=dict(repository=PK_REPO,commit=PK_PIN,path=PK_PATH,git_blob=PK_BLOB,
            sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw)),
        form_candidates=forms,form_candidate_count=len(forms),
        form_candidate_species_matches=sum(r["native_species_match"] and r["pkhex_species_match"] for r in forms))
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ("rows","form_candidates","unresolved")}|
        {"unresolved_count":len(result["unresolved"]),"unresolved_sample":result["unresolved"][:5]},sort_keys=True),flush=True)
if __name__=="__main__":main()
