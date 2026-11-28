"""Revalidate staged packages before incorporating them into the asset branch."""
import hashlib,json,shutil
from pathlib import Path
root=Path("image-assets")
incoming=Path("modern-download")
specs={s["game"]:s for s in json.loads(Path("catalog/modern_image_sources.json").read_text())["sources"]}
reports=[]
for package in sorted(incoming.glob("modern-*")):
    m=json.loads((package/"manifest.json").read_text())
    spec=specs[m["game"]]
    if (m["source_revision"],m["version"])!=(spec["revision"],spec["version"]): raise ValueError("wrong source revision")
    if m["group"] not in ("core","pokemon","items","ribbons"): raise ValueError("unexpected group")
    rows=json.loads((package/"_index/files.json").read_text())
    expected={r["path"] for r in rows}
    actual={p.relative_to(package).as_posix() for p in (package/"png").rglob("*.png")}
    if expected!=actual or len(rows)!=m["files"] or len(rows)!=len(expected):raise ValueError("PNG inventory mismatch")
    for r in rows:
        data=(package/r["path"]).read_bytes()
        if hashlib.sha256(data).hexdigest()!=r["sha256"] or len(data)!=r["byte_size"]:raise ValueError("PNG hash mismatch")
    for name,sha in m["evidence_hashes"].items():
        if "/" in name or "\\" in name or hashlib.sha256((package/"_evidence"/name).read_bytes()).hexdigest()!=sha:raise ValueError("evidence mismatch")
    target=root/m["game"]/m["version"]/m["group"]
    if target.exists(): raise FileExistsError(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copytree(package,target)
    reports.append(m)
if not reports: raise ValueError("no successful image package")
(root/"modern-manifest.json").write_text(json.dumps({"packages":reports,"total_files":sum(m["files"] for m in reports),"status":"partial_or_complete_by_package"},indent=2)+"\n")
print((root/"modern-manifest.json").read_text())
