"""Typed BDSP wild PKL codec, based on pinned EncounterArea8b."""
import argparse
import json
from pathlib import Path
import struct

SCHEMA = "bdsp-pkhex-wild-v1"

def decode(data):
    if len(data) < 8 or data[:2] != b"bs":
        raise ValueError("expected bs BinLinker")
    n = struct.unpack_from("<H", data, 2)[0]
    end = 4 + 4 * (n + 1)
    if not n or end > len(data):
        raise ValueError("invalid count")
    offsets = struct.unpack_from("<" + "I" * (n + 1), data, 4)
    if offsets[0] != end or offsets[-1] != len(data) or any(a >= b for a,b in zip(offsets, offsets[1:])):
        raise ValueError("invalid offsets or unsupported padding")
    areas = []
    for a,b in zip(offsets, offsets[1:]):
        block = data[a:b]
        if len(block) < 4 or (len(block)-4) % 4:
            raise ValueError("invalid area size")
        loc, typ, reserved = struct.unpack_from("<HBB", block)
        slots = []
        for word, lo, hi in struct.iter_unpack("<HBB", block[4:]):
            slots.append(dict(species=word & 1023, form=word >> 11, reserved_bit10=(word >> 10) & 1, level_min=lo, level_max=hi))
        areas.append(dict(location=loc, slot_type=typ, reserved=reserved, slots=slots))
    return dict(schema=SCHEMA, areas=areas)

def bounded(x, max_value):
    if type(x) is not int or not 0 <= x <= max_value:
        raise ValueError("integer out of bounds")
    return x

def encode(doc):
    if doc.get("schema") != SCHEMA:
        raise ValueError("wrong schema")
    areas = doc["areas"]
    if not 1 <= len(areas) <= 65535:
        raise ValueError("invalid area count")
    chunks = []
    for a in areas:
        block = bytearray(struct.pack("<HBB", bounded(a["location"],65535), bounded(a["slot_type"],255), bounded(a["reserved"],255)))
        for s in a["slots"]:
            word = bounded(s["species"],1023) | (bounded(s["form"],31)<<11) | (bounded(s["reserved_bit10"],1)<<10)
            block.extend(struct.pack("<HBB",word,bounded(s["level_min"],255),bounded(s["level_max"],255)))
        chunks.append(bytes(block))
    offsets = [4 + 4*(len(chunks)+1)]
    for b in chunks:
        offsets.append(offsets[-1]+len(b))
    return b"bs" + struct.pack("<H",len(chunks)) + struct.pack("<"+"I"*len(offsets),*offsets) + b"".join(chunks)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("decode","encode","verify"))
    p.add_argument("input",type=Path)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.mode=="verify":
        raw=a.input.read_bytes()
        d=decode(raw)
        if encode(d)!=raw:
            raise ValueError("roundtrip mismatch")
        print("PASS:",len(d["areas"]),"areas",sum(len(x["slots"]) for x in d["areas"]),"slots")
        return
    root=Path(__file__).resolve().parent.parent
    if a.output is None or root in (a.output.resolve(),*a.output.resolve().parents):
        p.error("output must be outside Hub")
    result=(json.dumps(decode(a.input.read_bytes()),indent=2)+"\n").encode() if a.mode=="decode" else encode(json.loads(a.input.read_text(encoding="utf-8")))
    with a.output.open("xb") as f:
        f.write(result)

if __name__=="__main__":
    main()
