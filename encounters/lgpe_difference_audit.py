"""Compare original positive-probability slots with expanded PKHeX reference.

This is a static comparison, not a native generator or legality decision.
"""
from collections import Counter, defaultdict

MEDIA = ("Ground","Water","Sky")

def native_slots(tables,mapping):
    result=defaultdict(list)
    for t,m in zip(tables,mapping,strict=True):
        if "zone_id_hex" in m and int(m["zone_id_hex"],16)!=t["ZoneID"]:
            raise ValueError("mapping order/identity mismatch")
        loc=m["pkhex_location_candidate"]
        for medium in MEDIA:
            for index,s in enumerate(t[medium+"Table"]):
                if s["Species"]<=0 or s["Probability"]<=0:
                    continue
                row={"zone_id_hex":f'{t["ZoneID"]:016x}',"medium":medium,"slot_index":index,
                     "species":s["Species"],"form":s["Form"],"probability":s["Probability"],
                     "level_min":t[medium+"TableLevelMin"],"level_max":t[medium+"TableLevelMax"],
                     "spawn_allowed":t[medium+"SpawnAllowed"],"spawn_count_max":t[medium+"SpawnCountMax"],
                     "encounter_rate":t[medium+"TableEncounterRate"]}
                row["basic_gate"]=bool(row["spawn_allowed"] and row["spawn_count_max"]>0 and row["encounter_rate"]>0)
                result[loc,s["Species"]].append(row)
    return result

def reference_slots(reference):
    direct,expanded=defaultdict(list),defaultdict(list)
    for ai,a in enumerate(reference["areas"]):
        for si,s in enumerate(a["slots"]):
            loc=a["location"]
            row={**s,"area_index":ai,"slot_index":si,"source_location":loc}
            direct[loc,s["species"]].append(row)
            expanded[loc,s["species"]].append(row)
            for bit,name in ((1,"to_area1"),(2,"to_area2")):
                if a[name] and s["crossover_flags"]&bit:
                    expanded[a[name],s["species"]].append(row)
    return direct,expanded

def detail(tables,mapping,reference):
    native=native_slots(tables,mapping)
    direct,expanded=reference_slots(reference)
    gated={k:[r for r in rows if r["basic_gate"]] for k,rows in native.items()}
    gated={k:v for k,v in gated.items() if v}
    def compare(a,b):
        ak,bk=set(a),set(b)
        return {"native":len(ak),"reference":len(bk),"matched":len(ak&bk),
                "native_only":len(ak-bk),"reference_only":len(bk-ak)}
    def rows_for(keys,source):
        return [{"location":k[0],"species":k[1],"rows":source[k]} for k in sorted(keys)]
    missing=set(native)-set(expanded)
    extra=set(expanded)-set(native)
    summary=Counter()
    level_fail=[]
    for key in sorted(set(native)&set(expanded)):
        ref=expanded[key]
        for row in native[key]:
            exact=any(s["level_min"]==row["level_min"] and s["level_max"]==row["level_max"] for s in ref)
            covered=any(s["level_min"]<=row["level_min"] and s["level_max"]>=row["level_max"] for s in ref)
            summary["compared_native_rows"]+=1
            summary["exact_range_rows"]+=int(exact)
            summary["single_reference_range_covers_rows"]+=int(covered)
            if not covered:
                level_fail.append({"location":key[0],"species":key[1],"native":row,"reference":ref})
    return {"status":"static_name_candidate_comparison_only",
            "direct":compare(native,direct),"expanded":compare(native,expanded),
            "basic_gate_expanded":compare(gated,expanded),
            "native_positive_rows_by_medium":dict(Counter(r["medium"] for rs in native.values() for r in rs)),
            "missing_rows":rows_for(missing,native),"extra_rows":rows_for(extra,expanded),
            "extra_pair_count_by_species":dict(sorted(Counter(k[1] for k in extra).items())),
            "level_summary":dict(summary),"level_not_covered":level_fail}
