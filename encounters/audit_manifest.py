"""Verify snapshot bytes and index consistency without original game payloads."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

ROOT = Path(__file__).resolve().parent.parent

def require(ok, message):
    if not ok:
        raise ValueError(message)

def safe(path):
    p = PurePosixPath(path)
    require(bool(p.parts) and not p.is_absolute() and ".." not in p.parts and "\\" not in path and ":" not in path, f"unsafe path: {path}")
    return p

def sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None

def main():
    m = json.loads((ROOT / "encounters/manifest.json").read_text(encoding="utf-8"))
    seen = set()
    for row in m["snapshots"]:
        dest = row["destination"]
        p = safe(dest)
        require(p.parts[:2] == ("encounters", "upstream"), dest)
        require(dest not in seen, f"duplicate destination: {dest}")
        seen.add(dest)
        require(sha(row["commit"]) and sha(row["source_git_blob"]), dest)
        data = (ROOT / p).read_bytes()
        digest = hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()
        require(digest == row["source_git_blob"], f"snapshot mismatch: {dest}")
    seen = set()
    for row in m["payload_index"]:
        safe(row["path"])
        safe(row["repository"])
        key = (row["game"], row["path"])
        require(key not in seen, f"duplicate payload: {key}")
        seen.add(key)
        require(sha(row["commit"]) and sha(row["git_blob"]), str(key))
        require(type(row["bytes"]) is int and row["bytes"] >= 0, str(key))
    index = json.loads((ROOT / "encounters/indexes/sv400-native-locations.json").read_text(encoding="utf-8"))
    require(index["source"] in m["payload_index"], "untracked SV source index")
    targets = index["targets"]
    require(index["status"] == "LOCATED_ONLY_NO_EXTRACTION_PERFORMED", "unexpected locator status")
    require(len(targets) == index["summary"]["targets"] == 61, "SV locator count")
    require(len({r["expected"] for r in targets}) == len(targets), "duplicate SV target")
    require(all(len(r["hits"]) == 1 and r["status"] == "LOCATED_NATIVE_INDEX" for r in targets), "unresolved SV target")
    require(len({r["hits"][0]["pack_index"] for r in targets}) == index["summary"]["selected_packs"] == 11, "SV pack count")
    print(f"PASS: {len(m['snapshots'])} snapshots, {len(m['payload_index'])} payload references, {len(targets)} SV locator targets")

if __name__ == "__main__":
    main()
