"""Group original road Sky parameters without using reference slots as input."""
from collections import defaultdict

FIELDS=("TrainerRankMin","TrainerRankMax","SkySpawnAllowed","SkySpawnCountMax","SkySpawnDuration","SkyTableEncounterRate","SkyTableLevelMin","SkyTableLevelMax","SkyTableRandChanceTotal")

def groups(tables,mapping,reference):
    groups=defaultdict(list)
    for t,m in zip(tables,mapping,strict=True):
        if "zone_id_hex" in m and int(m["zone_id_hex"],16)!=t["ZoneID"]:
            raise ValueError("mapping identity mismatch")
        loc=m["pkhex_location_candidate"]
        if not 3<=loc<=27:
            continue
        sig=(tuple(t[f] for f in FIELDS),tuple((s["Probability"],s["Species"],s["Form"]) for s in t["SkyTable"]))
        groups[sig].append({"location_candidate":loc,"zone_label":m.get("zone_label"),"zone_id_hex":f'{t["ZoneID"]:016x}'})
    main=defaultdict(set)
    for a in reference["areas"]:
        main[a["location"]].update(s["species"] for s in a["slots"])
    target={6,144,145,146,149}
    return [{"signature":dict(zip(FIELDS,sig[0])),"sky_slots":sig[1],"native_zone_count":len(rows),
             "zones":rows,"reference_all_five_locations":sorted({r["location_candidate"] for r in rows if target<=main[r["location_candidate"]]}),
             "reference_missing_any_locations":sorted({r["location_candidate"] for r in rows if not target<=main[r["location_candidate"]]})} for sig,rows in groups.items()]
