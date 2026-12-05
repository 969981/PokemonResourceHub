"""BDSP 1.3.0 pinned UnityFS v7 locator. No game data is distributed."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

HERE = Path(__file__).resolve().parent
LIMIT = 64 * 1024 * 1024
PREFIX = "assets/ugassets/datatable/"
EXPECTED = {PREFIX + f"ug_encounttable/ugencount_{n:02d}.asset" for n in (*range(2,13),20)}
EXPECTED.update(PREFIX + "ug_encounttable/" + n + ".asset" for n in ("ugpokemondata","ugpokemonpos","ugrandmark","ugspecialpokemon"))
EXPECTED.add(PREFIX + "ugencountlevel.asset")

class Reader:
    def __init__(self, data):
        self.data, self.pos = data, 0
    def take(self, n):
        if n < 0 or self.pos+n > len(self.data):
            raise ValueError("truncated UnityFS")
        v = self.data[self.pos:self.pos+n]
        self.pos += n
        return v
    def num(self, fmt):
        return struct.unpack(">"+fmt,self.take(struct.calcsize(">"+fmt)))[0]
    def string(self):
        end = self.data.find(b"\0", self.pos)
        if end < 0:
            raise ValueError("unterminated string")
        return self.take(end-self.pos+1)[:-1].decode("utf-8")
    def align(self):
        self.take((-self.pos)%16)

def lz4(data, size):
    if not 0 <= size <= LIMIT:
        raise ValueError("invalid decompressed length")
    r, out = Reader(data), bytearray()
    def ext(n):
        if n == 15:
            while True:
                v = r.take(1)[0]
                n += v
                if v != 255:
                    break
        return n
    while r.pos < len(data):
        t = r.take(1)[0]
        n = ext(t >> 4)
        if len(out)+n > size:
            raise ValueError("literal overflow")
        out.extend(r.take(n))
        if r.pos == len(data):
            break
        offset = int.from_bytes(r.take(2),"little")
        n = ext(t & 15)+4
        if not 0 < offset <= len(out) or len(out)+n > size:
            raise ValueError("invalid LZ4 match")
        # LZ4 overlapping copy, repeated pattern as needed.
        pattern = bytes(out[-offset:])
        out.extend((pattern*((n+offset-1)//offset))[:n])
    if len(out) != size:
        raise ValueError("LZ4 length mismatch")
    return bytes(out)

def expand(data, size, flags):
    codec = flags & 63
    if codec == 0 and len(data) == size:
        return data
    if codec in (2,3):
        return lz4(data,size)
    raise ValueError("unsupported UnityFS compression")

def unpack(raw):
    r = Reader(raw)
    if r.string() != "UnityFS" or r.num("I") != 7:
        raise ValueError("expected UnityFS v7")
    engine, revision = r.string(),r.string()
    size, compressed, uncompressed, flags = (r.num(x) for x in ("Q","I","I","I"))
    # Deliberately restrict to observed inline block-info, no extra padding flags.
    if size != len(raw) or flags != 67 or uncompressed > LIMIT:
        raise ValueError("unsupported bundle header")
    r.align()
    b = Reader(expand(r.take(compressed),uncompressed,flags))
    b.take(16)
    count = b.num("I")
    if not 1 <= count <= 10000:
        raise ValueError("invalid block count")
    blocks = [(b.num("I"),b.num("I"),b.num("H")) for _ in range(count)]
    if sum(x[0] for x in blocks)>LIMIT:
        raise ValueError("bundle expands beyond limit")
    n = b.num("I")
    if not 1 <= n <= 10000:
        raise ValueError("invalid directory count")
    nodes = [dict(offset=b.num("Q"),size=b.num("Q"),flags=b.num("I"),name=b.string()) for _ in range(n)]
    if b.pos != len(b.data):
        raise ValueError("unexpected block info tail")
    payload = b"".join(expand(r.take(c),u,f) for u,c,f in blocks)
    if r.pos != len(raw) or any(x["offset"]+x["size"]>len(payload) for x in nodes):
        raise ValueError("bundle bounds mismatch")
    if len({x["name"] for x in nodes}) != len(nodes):
        raise ValueError("duplicate directory names")
    return dict(engine=engine,revision=revision,flags=flags,block_count=count,expanded_bytes=len(payload),nodes=nodes),payload

def locate(data):
    result=[]
    for match in re.finditer(rb"assets/",data):
        i=match.start()
        if i<4:
            continue
        n=struct.unpack_from("<I",data,i-4)[0]
        if not 8<=n<=250 or i+n>len(data):
            continue
        value=data[i:i+n]
        if all(32<=v<127 for v in value):
            result.append(dict(offset=i,path=value.decode("ascii")))
    return result

def report(source):
    source=Path(source).resolve()
    manifest=json.loads((HERE/"manifest.json").read_text(encoding="utf-8"))
    rows=[r for r in manifest["payload_index"] if r["game"]=="BDSP" and r["kind"] in ("native_container_candidate","native_encounter_container_candidate")]
    if len(rows)!=4:
        raise ValueError("expected four pinned BDSP containers")
    results=[]
    for row in rows:
        p=(source/row["path"]).resolve()
        if source not in p.parents:
            raise ValueError("unsafe source path")
        raw=p.read_bytes()
        blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        if blob!=row["git_blob"] or len(raw)!=row["bytes"]:
            raise ValueError("source identity mismatch")
        header,payload=unpack(raw)
        found=[]
        for node in header["nodes"]:
            if node["flags"]==4:
                found.extend(dict(node=node["name"],**v) for v in locate(payload[node["offset"]:node["offset"]+node["size"]]))
        is_ug=row["path"].endswith("/UnderGround/data/ugdata")
        matches=[v for v in found if v["path"] in EXPECTED]
        if is_ug and (len(matches)!=17 or {v["path"] for v in matches}!=EXPECTED):
            raise ValueError("underground path coverage mismatch")
        if not is_ug and matches:
            raise ValueError("unexpected encounter path in other pinned bundle")
        results.append(dict(source=row,sha256=hashlib.sha256(raw).hexdigest(),**header,asset_path_count=len(found),encounter_paths=matches,status="native_container_decoded_asset_paths_located"))
    return dict(schema=1,containers=results,underground_paths=17,typetree_parsed=False,native_pkl_generated=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    output=a.output.resolve()
    if any(r in (output,*output.parents) for r in (HERE.parent,a.source.resolve())):
        raise ValueError("output must be outside Hub/source")
    result=report(a.source)
    with output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
        f.write("\n")

if __name__=="__main__":
    main()
