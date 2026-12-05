"""Correlate native appearance fields with pinned LGPE Personal form indices.

Restrict semantic claims to species 1..151. Other indices remain raw candidates.
"""
from collections import defaultdict
import struct

def correlate_forms(rows,personal):
    if len(personal)%84 or len(personal)<152*84:
        raise ValueError("invalid personal length")
    pairs=defaultdict(list)
    for row in rows:
        pairs[row["field0"],row["field1"]].append(row)
    result=[]
    for (s,f),rs in sorted(pairs.items()):
        mask=0
        for r in rs:
            mask|=r["field2"]
        out={"field0":s,"field1":f,"mask_union":mask,"appearance_indices":[r["index"] for r in rs],
             "scope":"gen1" if 1<=s<=151 else "unassigned_outside_gen1","personal_index":None}
        if 0<=s<len(personal)//84:
            base=s*84
            index=struct.unpack_from("<H",personal,base+0x1c)[0]
            count=personal[base+0x20]
            out.update(form_stats_index=index,form_count=count)
            candidate=s if f==0 else index+f-1 if index>0 and 0<f<count else None
            if candidate is not None and candidate<len(personal)//84:
                pos=candidate*84
                g=personal[pos+0x12]
                go=struct.unpack_from("<H",personal,pos+0x48)[0]
                expected={0:3,254:12,255:48}.get(g,15)
                out.update(personal_index=candidate,gender=g,go_species=go,gender_class_matches=mask==expected,go_species_matches=go==s)
        result.append(out)
    gen1=[r for r in result if r["scope"]=="gen1"]
    nonbase=[r for r in gen1 if r["field1"]>0]
    def matches(r):
        return r.get("gender_class_matches",False) and r.get("go_species_matches",False)
    return {"status":"static_form_index_correlation_only","pair_count":len(result),
            "gen1_pairs":len(gen1),"gen1_matches":sum(matches(r) for r in gen1),
            "gen1_nonbase_pairs":len(nonbase),"gen1_nonbase_matches":sum(matches(r) for r in nonbase),
            "other_pairs":len(result)-len(gen1),"rows":result}
