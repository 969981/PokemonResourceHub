"""Static special-species distribution audit; does not infer spawn rules."""
from collections import Counter
from lgpe_difference_audit import reference_slots
from lgpe_sky_signature import groups

TARGETS=(6,113,144,145,146,149)
MEDIA=("Ground","Water","OldRod","GoodRod","SuperRod","Sky")

def profile(tables,mapping,reference):
    if len(tables)!=len(mapping):
        raise ValueError("mapping length mismatch")
    native={s:[] for s in TARGETS}
    sky=set()
    sky_rows=0
    for t,m in zip(tables,mapping,strict=True):
        if "zone_id_hex" in m and int(m["zone_id_hex"],16)!=t["ZoneID"]:
            raise ValueError("mapping identity mismatch")
        loc=m["pkhex_location_candidate"]
        if any(s["Species"]>0 and s["Probability"]>0 for s in t["SkyTable"]):
            sky.add(loc)
            sky_rows+=1
        for medium in MEDIA:
            for idx,s in enumerate(t[medium+"Table"]):
                if s["Species"] in native:
                    native[s["Species"]].append({"location_candidate":loc,"zone_id_hex":f'{t["ZoneID"]:016x}',"medium":medium,"slot":idx,"probability":s["Probability"],"form":s["Form"],"level_min":t[medium+"TableLevelMin"],"level_max":t[medium+"TableLevelMax"]})
    direct,expanded=reference_slots(reference)
    result={}
    for species in TARGETS:
        d={k[0]:v for k,v in direct.items() if k[1]==species}
        e={k[0]:v for k,v in expanded.items() if k[1]==species}
        slots=[s for rows in d.values() for s in rows]
        ranges=Counter(f'{s["level_min"]}-{s["level_max"]}' for s in slots)
        flags=Counter(s["crossover_flags"] for s in slots)
        n={r["location_candidate"] for r in native[species] if r["probability"]>0 and r["medium"] in ("Ground","Water","Sky")}
        result[species]={"native_records":native[species],"native_positive_locations":sorted(n),
                         "reference_slots":len(slots),"reference_main_locations":sorted(d),
                         "reference_expanded_locations":sorted(e),"reference_extra_locations":sorted(set(e)-n),
                         "reference_range_counts":dict(sorted(ranges.items())),
                         "reference_flag_counts":dict(sorted(flags.items())),
                         "active_sky_routes_absent_from_main":sorted({x for x in sky if 3<=x<=27}-set(d))}
    def signature(s):
        return sorted((k[0],r["level_min"],r["level_max"],r["crossover_flags"]) for k,rs in direct.items() if k[1]==s for r in rs)
    return {"status":"static_reference_pattern_only",
            "road_sky_signatures":groups(tables,mapping,reference),
            "native_positive_sky_zone_rows":sky_rows,
            "native_positive_sky_locations":sorted(sky),
            "species":result,
            "reference_charizard_dragonite_identical":signature(6)==signature(149),
            "reference_three_birds_identical":signature(144)==signature(145)==signature(146)}
