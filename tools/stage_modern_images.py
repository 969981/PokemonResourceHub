"""Stage original decoded images with source-local evidence, not guessed semantic IDs."""
import argparse
import hashlib
import json
import shutil
import sqlite3
import struct
from pathlib import Path
from contextlib import closing

def digest(data):
    return hashlib.sha256(data).hexdigest()

def png_size(path):
    with path.open("rb") as f:
        b=f.read(24)
    if len(b)!=24 or b[:8]!=b"\x89PNG\r\n\x1a\n" or b[12:16]!=b"IHDR":
        raise ValueError("invalid PNG "+str(path))
    w,h=struct.unpack(">II",b[16:24])
    if not w or not h: raise ValueError("invalid dimensions")
    return w,h

def stage(game,group,source,output,root):
    specs=json.loads((root/"catalog/modern_image_sources.json").read_text())["sources"]
    spec=next(s for s in specs if s["game"]==game)
    source=source.resolve()
    output=output.resolve()
    if output.exists(): raise FileExistsError(output)
    output.mkdir(parents=True)
    rows=[]
    for p in sorted(source.rglob("*.png")):
        if not p.is_file(): continue
        rel=p.relative_to(source).as_posix()
        if p.is_symlink() or ".." in Path(rel).parts: raise ValueError(rel)
        w,h=png_size(p)
        dest=output/"png"/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        data=p.read_bytes()
        dest.write_bytes(data)
        if digest(dest.read_bytes())!=digest(data): raise ValueError("copy hash mismatch")
        rows.append(dict(path="png/"+rel,export_path=rel,sha256=digest(data),byte_size=len(data),width=w,height=h,usage="unclassified",mapping_status="native_texture_candidate"))
    if not rows: raise ValueError("no actual PNG produced")
    if game=="LGPE" and len(rows)!=725: raise ValueError("LGPE expected 725 core icons")
    idx=output/"_index"
    idx.mkdir()
    (idx/"files.json").write_text(json.dumps(rows,indent=2)+"\n",encoding="utf-8")
    evidence=output/"_evidence";evidence.mkdir()
    return spec,rows,evidence

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--game",required=True);p.add_argument("--group",default="core")
    p.add_argument("--source",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    p.add_argument("--evidence",action="append",default=[],type=Path)
    p.add_argument("--bdsp-db",type=Path)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    spec,rows,ev=stage(a.game,a.group,a.source,a.out,root)
    evidence_hashes={}
    for i,pth in enumerate(a.evidence):
        if not pth.is_file() or pth.suffix.lower() not in (".json",".jsonl",".csv"):
            raise ValueError("missing/unsupported evidence: "+str(pth))
        dest=ev/(str(i)+"-"+pth.name)
        shutil.copyfile(pth,dest)
        evidence_hashes[dest.name]=digest(dest.read_bytes())
    if a.bdsp_db:
        with closing(sqlite3.connect(a.bdsp_db.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            db.row_factory=sqlite3.Row
            records=[dict(r) for r in db.execute("SELECT * FROM image_lookup WHERE status='validated_png'")]
        dest=ev/"bdsp_image_lookup.json"
        dest.write_text(json.dumps(records,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        evidence_hashes[dest.name]=digest(dest.read_bytes())
    report=dict(schema_version=1,game=a.game,version=spec["version"],source_revision=spec["revision"],repository=spec["repository"],group=a.group,files=len(rows),unique_hashes=len({r["sha256"] for r in rows}),mapping_status="inventory_only_until_native_mapping_reviewed",evidence_hashes=evidence_hashes)
    (a.out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2))
if __name__=="__main__": main()
