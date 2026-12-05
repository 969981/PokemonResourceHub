"""Restore indexed payloads from local pinned source Git checkouts."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess

def safe_path(value):
    p = PurePosixPath(value)
    if not p.parts or p.is_absolute() or ".." in p.parts or "\\" in value or ":" in value:
        raise ValueError("unsafe relative path: " + value)
    return p

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", required=True, type=Path, help="directory containing owner/repo checkouts")
    parser.add_argument("--output", required=True, type=Path, help="new directory outside this repository")
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    out = args.output.resolve()
    if out.exists() or out == here.parent or here.parent in out.parents:
        parser.error("output must be new and outside PokemonResourceHub")
    rows = json.loads((here / "manifest.json").read_text(encoding="utf-8"))["payload_index"]
    verified = []
    for row in rows:
        repo = args.sources.resolve().joinpath(*safe_path(row["repository"]).parts)
        path = safe_path(row["path"])
        data = subprocess.check_output(["git", "-C", str(repo), "show", row["commit"] + ":" + path.as_posix()])
        digest = hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()
        if len(data) != row["bytes"] or digest != row["git_blob"]:
            raise ValueError("source blob mismatch: " + row["path"])
        dest = out.joinpath(*safe_path(row["game"]).parts, *path.parts)
        verified.append((dest, data, {**row, "sha256": hashlib.sha256(data).hexdigest()}))
    out.mkdir(parents=True, exist_ok=False)
    for dest, data, _ in verified:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as f:
            f.write(data)
    (out / "materialization-receipt.json").write_text(json.dumps([r for _, _, r in verified], indent=2) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
