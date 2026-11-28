"""Materialize byte-verified image snapshots from audited manifests."""
import hashlib
import json
import shutil
from pathlib import Path, PurePosixPath

def safe(root, rel):
    p=PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts or "\\" in rel or ":" in rel:
        raise ValueError("unsafe path: "+rel)
    result=(root/Path(*p.parts)).resolve()
    if root.resolve() not in result.parents:
        raise ValueError("path outside root: "+rel)
    return result

def copy_set(source, target, rows_file, metadata, expected):
    rows=json.loads(rows_file.read_text(encoding="utf-8"))
    if len(rows)!=expected or len({r["path"] for r in rows})!=expected:
        raise ValueError("unexpected image count")
    for r in rows:
        data=safe(source,r["path"]).read_bytes()
        if hashlib.sha256(data).hexdigest()!=r["sha256"] or len(data)!=r["byte_size"]:
            raise ValueError("source changed: "+r["path"])
        dest=safe(target,r["path"])
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)
        if hashlib.sha256(dest.read_bytes()).hexdigest()!=r["sha256"]:
            raise ValueError("copy verification failed")
    index=target/"_index"
    index.mkdir(parents=True,exist_ok=True)
    for p in metadata:
        shutil.copyfile(p,index/p.name)
    print(f"{target}: {len(rows)} verified files")
    return len(rows)

def main():
    pk=Path("build/pkhex"); ho=Path("build/home"); out=Path("image-assets")
    pm=json.loads((pk/"manifest.json").read_text()); hm=json.loads((ho/"manifest.json").read_text())
    pt=out/"PKHEX"/pm["source_commit"]
    pn=copy_set(Path("upstream/PKHeX"),pt,pk/"json/files.json",[pk/"manifest.json"]+[pk/"json"/(n+".json") for n in ("files","aliases","sprite_candidates","special_sprites","business_aliases","ball_items","issues","source_files")],7405)
    hn=copy_set(Path("upstream/HOME/HomeImageResources"),out/"HOME"/hm["version"],ho/"home_images.json",[ho/"manifest.json"]+[ho/(n+".json") for n in ("home_images","home_selectors","home_auxiliary","home_dimension_issues")],7484)
    notices=pt/"_notices"; notices.mkdir(exist_ok=True)
    for name in ("LICENSE","LICENSE.md","LICENSE.txt","COPYING","README.md"):
        p=Path("upstream/PKHeX")/name
        if p.is_file(): shutil.copyfile(p,notices/name)
    report={"pkhex":pn,"home":hn,"total":pn+hn,"status":"byte_verified","source_commits":{"PKHEX":pm["source_commit"],"HOME":hm["source_commit"]}}
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
if __name__=="__main__":
    main()
