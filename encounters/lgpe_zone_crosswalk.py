"""Exact native ZoneID to AHTB label crosswalk; never infer PKHeX IDs."""
import argparse
import json
from pathlib import Path
from lgpe_native import HERE, native, digest

def join(zone_doc, encounter_doc):
    labels = {}
    for e in zone_doc["entries"]:
        key = int(e["hash"], 16)
        if key in labels:
            raise ValueError("duplicate AHTB hash")
        labels[key] = e
    seen = set()
    rows = []
    for index, t in enumerate(encounter_doc["tables"]):
        key = t["ZoneID"]
        if type(key) is not int or not 0 <= key < 2**64 or key in seen:
            raise ValueError("invalid or duplicate ZoneID")
        seen.add(key)
        e = labels.get(key)
        if e is None:
            raise ValueError(f"unknown native ZoneID {key:016x}")
        rows.append(dict(table_index=index, zone_id_hex=f"{key:016x}", zone_label=e["label"], zone_table_index=e["index"], pkhex_location_id=None, status="native_label_verified_only"))
    return rows

def run(source, output):
    source, output = Path(source).resolve(), Path(output).resolve()
    if output.exists() or HERE.parent in (output, *output.parents) or source in (output, *output.parents):
        raise ValueError("output must be new and outside Hub/source")
    m = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    def read(name, kind):
        rows = [r for r in m["payload_index"] if r["game"] == "LGPE" and r["kind"] == kind and Path(r["path"]).name == name]
        if len(rows) != 1:
            raise ValueError("ambiguous source")
        r = rows[0]
        p = (source / r["path"]).resolve()
        if source not in p.parents:
            raise ValueError("unsafe path")
        b = p.read_bytes()
        if len(b) != r["bytes"] or digest(b) != r["git_blob"]:
            raise ValueError("source mismatch")
        return b, r
    raw, evidence = read("ZoneNameHashTable.tbl", "native_zone_index")
    z = native.tbl_labels(raw)
    editions = {}
    for edition in ("p", "e"):
        b, r = read(f"encount_data_{edition}.bin", "native")
        rows = join(z, native.encounters(b))
        editions[edition] = {"source": r, "rows": rows}
    with output.open("x", encoding="utf-8") as f:
        json.dump({"schema": 1, "zone_source": evidence, "zone_count": len(z["entries"]), "editions": editions}, f, indent=2)
        f.write("\n")
    print("PASS native label join:", *(len(x["rows"]) for x in editions.values()))

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    run(a.source, a.output)
