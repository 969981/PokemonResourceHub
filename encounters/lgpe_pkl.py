"""Typed LGPE PKHeX wild PKL codec; not a native location mapping."""
import argparse
import json
import struct
from pathlib import Path

SCHEMA = "lgpe-pkhex-wild-v1"
PIN = "a5311f9f55a84376fd2e2499b25d9fb9640d9f2d"

def decode(data):
    if len(data) < 8 or data[:2] != b"gg":
        raise ValueError("expected gg BinLinker")
    count = struct.unpack_from("<H", data, 2)[0]
    end = 4 + 4 * (count + 1)
    if not count or end > len(data):
        raise ValueError("invalid count")
    offsets = struct.unpack_from("<" + "I" * (count + 1), data, 4)
    if offsets[0] != end or offsets[-1] != len(data) or any(a >= b for a, b in zip(offsets, offsets[1:])):
        raise ValueError("invalid offsets or unsupported padding")
    areas = []
    for a, b in zip(offsets, offsets[1:]):
        block = data[a:b]
        if len(block) < 4 or (len(block) - 4) % 4:
            raise ValueError("invalid area length")
        loc, reserved, to1, to2 = block[:4]
        slots = [dict(zip(("species", "crossover_flags", "level_min", "level_max"), block[i:i+4])) for i in range(4, len(block), 4)]
        areas.append(dict(location=loc, reserved=reserved, to_area1=to1, to_area2=to2, slots=slots))
    return dict(schema=SCHEMA, areas=areas)

def u8(x):
    if type(x) is not int or not 0 <= x <= 255:
        raise ValueError("byte out of range")
    return x

def encode(doc):
    if doc.get("schema") != SCHEMA:
        raise ValueError("wrong schema")
    areas = doc["areas"]
    if not 1 <= len(areas) <= 65535:
        raise ValueError("area count out of range")
    chunks = []
    for a in areas:
        block = bytearray(u8(a[k]) for k in ("location", "reserved", "to_area1", "to_area2"))
        for s in a["slots"]:
            block.extend(u8(s[k]) for k in ("species", "crossover_flags", "level_min", "level_max"))
        chunks.append(bytes(block))
    offsets = [4 + 4 * (len(chunks) + 1)]
    for b in chunks:
        offsets.append(offsets[-1] + len(b))
    return b"gg" + struct.pack("<H", len(chunks)) + struct.pack("<" + "I" * len(offsets), *offsets) + b"".join(chunks)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("decode", "encode", "verify"))
    p.add_argument("input", type=Path)
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    if a.mode == "verify":
        raw = a.input.read_bytes()
        doc = decode(raw)
        if encode(doc) != raw:
            raise ValueError("roundtrip mismatch")
        print("PASS:", len(doc["areas"]), "areas,", sum(len(x["slots"]) for x in doc["areas"]), "slots")
        return
    if a.output is None or Path(__file__).resolve().parent.parent in (a.output.resolve(), *a.output.resolve().parents):
        p.error("output must be outside Hub")
    result = (json.dumps(decode(a.input.read_bytes()), indent=2) + "\n").encode() if a.mode == "decode" else encode(json.loads(a.input.read_text(encoding="utf-8")))
    with a.output.open("xb") as f:
        f.write(result)

if __name__ == "__main__":
    main()
