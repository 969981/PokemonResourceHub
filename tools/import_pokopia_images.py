"""Import pinned, derived Pokopia PNGs without asserting semantic identities."""
import argparse
import csv
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from PIL import Image

REVISION = "b6e9bdb390a7e50657e425436b4c50f5fe301db7"
SOURCE = "969981/poko_resources"
PREFIX = Path("UnPack/2.0.1/Resources")
GROUPS = {
    "items": (["Items/Native_2.0.1/Icons", "Items/Native_2.0.1/Extra14Candidates", "Items/Native_2.0.1/Extra272Candidates"], 1619),
    "pokemon": (["Pokemon/NativeCandidates/pokemon", "Pokemon/NativeCandidates/pokemon_uni", "Pokemon/NativeRecoveryM25/Icons"], 636),
    "villagers": (["Villagers/Native_2.0.1/Icons"], 307),
    "skills": (["Skills/Native_2.0.1/Icons"], 14),
    "reactions": (["Reactions/Native_2.0.1/Icons"], 40),
    "ui_textures": ([f"Textures/MiscNativeBatches/batch_{i:02d}/Images" for i in range(17)], 3930),
}
EVIDENCE = [
    "Items/Native_2.0.1/native_icon_manifest.csv",
    "Items/Native_2.0.1/native_icon_complete_catalog.csv",
    "Items/Native_2.0.1/Extra14Candidates/manifest.csv",
    "Items/Native_2.0.1/Extra272Candidates/manifest.csv",
    "Pokemon/NativeCandidates/pokemon_native_manifest.csv",
    "Pokemon/NativeRecoveryM25/m25_5_native_icon_export_manifest.csv",
    "Pokemon/NativeRecoveryM25/m25_8_complete_native_629_kids_icon_source_index.csv",
    "Pokemon/pokemon_identity_crosswalk.csv",
    "Villagers/Native_2.0.1/native_icon_crosswalk.csv",
    "Villagers/Native_2.0.1/M25/m25_6_complete_378_villager_candidate_inventory.csv",
    "Skills/Native_2.0.1/native_icon_crosswalk.csv",
    "Reactions/Native_2.0.1/native_icon_crosswalk.csv",
    "Textures/Indexes/native_misc_png_catalog.csv",
] + [f"Textures/MiscNativeBatches/batch_{i:02d}/misc_native_sample_manifest.csv" for i in range(17)]

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def build(checkout, dest):
    checkout, dest = Path(checkout).resolve(), Path(dest).resolve()
    revision = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
    if revision != REVISION:
        raise ValueError("source revision mismatch")
    if dest.exists():
        raise FileExistsError(dest)
    root = checkout / PREFIX
    rows, hashes, evidence, counts = [], {}, [], {}
    for rel in EVIDENCE:
        p = root / rel
        if not p.is_file():
            raise FileNotFoundError(p)
        target = dest / "_evidence" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, target)
        evidence.append({"path":target.relative_to(dest).as_posix(),"source_path":(PREFIX/rel).as_posix(),"sha256":digest(p)})
        with p.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                source_path = (row.get("png_path") or "").replace("\\", "/")
                sha = row.get("png_sha256") or ""
                if source_path.startswith(PREFIX.as_posix()+"/") and len(sha)==64:
                    hashes.setdefault(source_path,set()).add(sha.lower())
    for category, (dirs, expected) in GROUPS.items():
        count = 0
        for directory in dirs:
            folder = root / directory
            if not folder.is_dir():
                raise FileNotFoundError(folder)
            for p in sorted(folder.rglob("*.png")):
                if p.is_symlink():
                    raise ValueError("unexpected symlink")
                rel = p.relative_to(root)
                source_path = (PREFIX / rel).as_posix()
                sha = digest(p)
                if source_path in hashes and hashes[source_path] != {sha}:
                    raise ValueError("upstream PNG SHA mismatch: "+source_path)
                with Image.open(p) as im:
                    if im.format != "PNG": raise ValueError("not PNG: "+source_path)
                    w,h = im.size
                    im.verify()
                with Image.open(p) as im:
                    im.load()
                target = dest / "png" / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p,target)
                if digest(target)!=sha: raise ValueError("copy SHA mismatch")
                rows.append({"path":target.relative_to(dest).as_posix(),"source_path":source_path,"sha256":sha,"byte_size":p.stat().st_size,"width":w,"height":h,"category":category,"mapping_status":"native_texture_candidate","upstream_hash_matched":source_path in hashes})
                count += 1
        # The pinned checkout is authoritative; independently enumerate the tracked files.
        tracked = set()
        for directory in dirs:
            paths = subprocess.check_output(["git","-C",str(checkout),"ls-files","-z","--",(PREFIX/directory).as_posix()]).decode("utf-8").split("\0")
            tracked.update(p for p in paths if p.endswith(".png"))
        actual = {r["source_path"] for r in rows if r["category"] == category}
        if actual != tracked: raise ValueError(f"{category}: Git inventory mismatch")
        if count != expected:
            if category != "pokemon" or count != 635:
                raise ValueError(f"{category}: {count} != {expected}")
            print("Pinned checkout has 635 Pokemon PNGs, not the earlier tree estimate of 636.")
        counts[category]=count
    dump(dest/"files.json",rows)
    dump(dest/"manifest.json",{"schema_version":1,"game":"POKOPIA","version":"2.0.1","source_repository":SOURCE,"source_revision":REVISION,"files":len(rows),"unique_content":len({r["sha256"] for r in rows}),"categories":counts,"planned_categories":{k:v[1] for k,v in GROUPS.items()},"upstream_hash_matches":sum(r["upstream_hash_matched"] for r in rows),"evidence":evidence,"mapping_status":"candidate_only","coverage_status":"selected_native_exports_not_complete_game"})
    print(json.dumps(counts), "total",len(rows))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--checkout",required=True)
    p.add_argument("--dest",required=True)
    a=p.parse_args()
    build(a.checkout,a.dest)
