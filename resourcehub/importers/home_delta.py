"""HUB-077: inventory-only HOME delta, SHA256 aliases, optional local unique payload.

Never changes either checkout, infers business IDs, or publishes game assets.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from resourcehub.database.modern import png_size
from resourcehub.database.unified import safe_path

HOME_REV = "624659f07ac7b9bd0c35e1bfb99badb2a07ff7b7"
BASE_REV = "c0addc5840a3cf21c9199ecb6ee1c9ea718189c0"

def git_head(root):
    return subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()

def scan(root):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("missing image root")
    rows, folded = {}, set()
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            raise ValueError("symlink in image tree")
        if not p.is_file() or p.suffix.lower() != ".png":
            continue
        rel = p.relative_to(root).as_posix()
        safe_path(root, rel)
        if rel.casefold() in folded:
            raise ValueError("case-fold collision: " + rel)
        folded.add(rel.casefold())
        data = p.read_bytes()
        w, h = png_size(p)
        rows[rel] = dict(sha256=hashlib.sha256(data).hexdigest(),
                         byte_size=len(data), width=w, height=h)
    return rows

def audit(upstream, baseline):
    source, base = scan(upstream), scan(baseline)
    if not source or not base:
        raise ValueError("empty image inventory")
    if set(base) - set(source):
        raise ValueError("unexpected baseline-only paths")
    for rel, row in base.items():
        if source[rel] != row:
            raise ValueError("baseline path drift: " + rel)
    targets = {}
    for rel, row in sorted(base.items()):
        targets.setdefault(row["sha256"], rel)
    rows, counts = [], Counter()
    for rel in sorted(set(source) - set(base)):
        row = source[rel]
        sha = row["sha256"]
        if sha in targets:
            kind = "existing_content_alias" if targets[sha] in base else "delta_content_alias"
        else:
            kind = "new_unique_payload"
            targets[sha] = rel
        rows.append(dict(source_path=rel, target_path=targets[sha],
                         category=rel.split("/")[0], disposition=kind,
                         mapping_status="archive_path_only", **row))
        counts[kind] += 1
    return dict(schema_version=1, source="HOME", version="4.1.0",
                source_paths=len(source), baseline_paths=len(base),
                missing_paths=len(rows), counts=dict(counts),
                categories=dict(sorted(Counter(r["category"] for r in rows).items())),
                rows=rows)

def materialize(report, upstream, dest):
    """Optional local staging only; aliases retain their original path in the manifest."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=False)
    try:
        for r in report["rows"]:
            if r["disposition"] != "new_unique_payload":
                continue
            src = safe_path(upstream, r["source_path"])
            out = safe_path(dest, r["target_path"])
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, out)
            if hashlib.sha256(out.read_bytes()).hexdigest() != r["sha256"]:
                raise ValueError("payload hash mismatch")
    except BaseException:
        shutil.rmtree(dest)
        raise

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--upstream", required=True, type=Path)
    p.add_argument("--baseline", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--local-payload", type=Path)
    a = p.parse_args()
    if git_head(a.upstream) != HOME_REV or git_head(a.baseline) != BASE_REV:
        raise ValueError("pinned checkout mismatch")
    upstream = a.upstream / "HomeImageResources"
    baseline = a.baseline / "image-assets/HOME/4.1.0"
    for dest in (a.out, a.local_payload):
        if dest is not None and any(root.resolve() == dest.resolve() or root.resolve() in dest.resolve().parents for root in (a.upstream, a.baseline)):
            raise ValueError("output must be outside both checkouts")
    report = audit(upstream, baseline)
    report.update(source_revision=HOME_REV, baseline_revision=BASE_REV)
    if a.out.exists():
        raise FileExistsError(a.out)
    if a.local_payload:
        materialize(report, upstream, a.local_payload)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(json.dumps({k:v for k,v in report.items() if k != "rows"}, indent=2))

if __name__ == "__main__":
    main()
