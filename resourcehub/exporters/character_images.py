"""Materialize existing character-related PNG candidates with strict file evidence."""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path, PurePosixPath
from resourcehub.database.unified import safe_path

# Deliberately conservative; trainer-card assets may be frames/backgrounds.
PATTERN=re.compile(r"(?:^|[/_ .-])(?:npc|character|chara|trainer|trnr|avatar|portrait|mugshot|faceicon|gymleader|rival|dialogue)(?:$|[/_ .-]|\d)",re.I)
PACKAGES=("ZA/2.0.2/core","SWSH/1.3.2/core","LGPE/1.0.2/auxiliary",
          "BDSP/1.3.0/auxiliary","LA/1.1.1/business-images")

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()

def classify(row):
    parts=PurePosixPath(row["path"]).parts
    if len(parts)>1 and parts[1] in ("characters","avatars","trainer_cards"):
        return parts[1]
    native=row.get("native_evidence") or {}
    values=[row.get("source_path"),row.get("object_name"),row.get("texture_name"),
            native.get("name"),native.get("texture_name"),native.get("source")]
    if any(PATTERN.search(str(v)) for v in values if v):
        return "unclassified_character_candidate"
    return None

def export(root,out):
    out.mkdir(parents=True,exist_ok=False)
    result=[]
    for rel in PACKAGES:
        package=root/rel
        idx=package/"_index/files.json" if (package/"_index/files.json").is_file() else package/"files.json"
        rows=json.loads(idx.read_text(encoding="utf-8"))
        manifest=json.loads((package/"manifest.json").read_text(encoding="utf-8"))
        if len(rows)!=manifest["files"]:raise ValueError("package index count mismatch "+rel)
        if "files_sha256" in manifest and sha(idx)!=manifest["files_sha256"]:
            raise ValueError("package index hash mismatch "+rel)
        for row in rows:
            category=classify(row)
            if not category:continue
            src=safe_path(package,row["path"])
            if sha(src)!=row["sha256"]:raise ValueError("image hash mismatch "+str(src))
            game=rel.split("/")[0]
            dest=out/game/"characters"/category/(row["sha256"]+".png")
            dest.parent.mkdir(parents=True,exist_ok=True)
            if not dest.exists(): shutil.copyfile(src,dest)
            result.append(dict(game=game,category=category,path=dest.relative_to(out).as_posix(),
                               source_package=rel,source_path=row["path"],
                               source_revision=manifest["source_revision"],sha256=row["sha256"],
                               native_evidence=row,identity_status="candidate"))
    (out/"character-index.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    counts={g:sum(r["game"]==g for r in result) for g in sorted({p.split("/")[0] for p in PACKAGES})}
    (out/"manifest.json").write_text(json.dumps(dict(files=len({r["path"] for r in result}),logical_records=len(result),counts=counts,coverage_status="partial_candidate_export"),indent=2)+"\n",encoding="utf-8")
    if not result: raise ValueError("empty character candidate export")
    return counts

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--assets",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(export(a.assets,a.out),indent=2))

if __name__=="__main__": main()
