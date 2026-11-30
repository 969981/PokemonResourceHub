"""Decode the five indexed LGPE encounter inputs using pinned upstream functions."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "upstream/LGPE/src"))
from lgpe_research import gamedata_decode as native

DECODERS = {
    "encount_data_p.bin": native.encounters,
    "encount_data_e.bin": native.encounters,
    "event_encount.bin": native.encounter_static_7b,
    "add_poke.bin": native.encounter_gift_7b,
    "field_trade_data.bin": native.encounter_trade_7b,
}

def digest(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def run(source, output, manifest=None):
    source, output = Path(source).resolve(), Path(output).resolve()
    if output.exists() or HERE.parent in (output, *output.parents) or source in (output, *output.parents):
        raise ValueError("output must be new, outside source and Hub")
    m = manifest if manifest is not None else json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    rows = [r for r in m["payload_index"] if r["game"] == "LGPE" and r["kind"] == "native" and Path(r["path"]).name in DECODERS]
    if len(rows) != len(DECODERS) or {Path(r["path"]).name for r in rows} != set(DECODERS):
        raise ValueError("expected exactly five indexed native inputs")
    prepared = []
    for row in rows:
        rel = Path(row["path"])
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("unsafe source path")
        path = (source / rel).resolve()
        if source not in path.parents:
            raise ValueError("source escapes root")
        data = path.read_bytes()
        if len(data) != row["bytes"] or digest(data) != row["git_blob"]:
            raise ValueError("source mismatch: " + str(rel))
        doc = DECODERS[rel.name](data)
        if "raw_hex" in doc and bytes.fromhex(doc["raw_hex"]) != data:
            raise ValueError("raw reconstruction mismatch")
        records = doc.get("tables", doc.get("entries"))
        payload = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode()
        reference = [r for r in m["payload_index"] if r["game"] == "LGPE" and r["kind"] == "derived_or_audit" and Path(r["path"]).name == rel.with_suffix(".json").name]
        if len(reference) != 1:
            raise ValueError("expected one indexed decoded reference")
        ref = reference[0]
        ref_path = (source / ref["path"]).resolve()
        if source not in ref_path.parents:
            raise ValueError("reference escapes source")
        ref_data = ref_path.read_bytes()
        if len(ref_data) != ref["bytes"] or digest(ref_data) != ref["git_blob"]:
            raise ValueError("reference blob mismatch")
        if json.loads(ref_data) != doc:
            raise ValueError("decoded JSON semantic mismatch: " + rel.name)
        prepared.append((rel.with_suffix(".json").name, payload, {"source": row, "input_sha256": hashlib.sha256(data).hexdigest(), "output_sha256": hashlib.sha256(payload).hexdigest(), "records": len(records), "reference": ref, "reference_semantic_match": True, "reference_byte_match": payload == ref_data}))
    output.mkdir(parents=True, exist_ok=False)
    for name, payload, _ in prepared:
        (output / name).write_bytes(payload)
    (output / "receipt.json").write_text(json.dumps([r for _, _, r in prepared], indent=2) + "\n", encoding="utf-8")
    return len(prepared)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True, help="pinned LGPE repository or materialized LGPE directory")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    print("Decoded and compared:", run(a.source, a.output))
