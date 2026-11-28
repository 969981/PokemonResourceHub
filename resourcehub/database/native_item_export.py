"""Export native Item ID PNGs from an accepted catalog without elevating evidence."""
import argparse,csv,hashlib,json,re,shutil,sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from resourcehub.database.unified import safe_path

GRADES={"static_table_match":("items/icon","verified_crosswalk"),
        "candidate_zero_pad":("candidates/zero-pad","candidate"),
        "static_equivalent_placeholder":("candidates/placeholder","placeholder")}
EXPECTED={"ZA":{"static_table_match":535},"SV":{"static_table_match":827,"candidate_zero_pad":307,"static_equivalent_placeholder":14},
          "SWSH":{"static_table_match":964,"placeholder":644}}
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def export_path(source,version,item_id,grade):
    if source not in EXPECTED or not re.fullmatch(r"\d+(?:\.\d+)+",version) or item_id<0:raise ValueError("invalid item identity")
    return f"{source}/{version}/{GRADES[grade][0]}/item_{item_id:04d}.png"
def write_jsonl(p,rows):
    with p.open("w",encoding="utf-8",newline="\n") as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+"\n")
def export(database,assets,out):
    database,assets,out=map(lambda p:Path(p).resolve(),(database,assets,out))
    if out.exists() or out==assets or assets in out.parents:raise ValueError("invalid output")
    with closing(sqlite3.connect(database.as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        if db.execute("PRAGMA user_version").fetchone()[0]!=2 or db.execute("SELECT value FROM catalog_meta WHERE key='native_item_schema'").fetchone()[0]!="1":
            raise ValueError("expected native item extension")
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("database integrity")
        records=[dict(r) for r in db.execute("""SELECT i.source_id,s.version,s.revision,i.item_id,i.icon_name,i.internal_name,
            i.mapping_grade,i.runtime_verified,i.table_sha256,e.original_resource_path,e.evidence_json,
            f.relative_path,f.sha256,a.byte_size,a.width,a.height,f.status AS file_status,
            (SELECT count(*) FROM resource_lookup l WHERE l.source_id=i.source_id AND l.namespace=i.source_id||'.NativeItemID'
             AND l.kind='item' AND l.business_key=CAST(i.item_id AS TEXT) AND l.variant='' AND l.file_id=e.file_id) AS lookup_count,
            (SELECT l.status FROM resource_lookup l WHERE l.source_id=i.source_id AND l.namespace=i.source_id||'.NativeItemID'
             AND l.kind='item' AND l.business_key=CAST(i.item_id AS TEXT) AND l.variant='' AND l.file_id=e.file_id) AS lookup_status
            FROM native_item i JOIN catalog_source s ON s.id=i.source_id
            JOIN native_item_image_evidence e ON e.source_id=i.source_id AND e.item_id=i.item_id AND e.grade=i.mapping_grade
            LEFT JOIN asset_file f ON f.source_id=e.source_id AND f.id=e.file_id
            LEFT JOIN content_asset a ON a.sha256=f.sha256 ORDER BY i.source_id,i.item_id""")]
        names=[dict(r) for r in db.execute("SELECT source_id,item_id,language,display_name,evidence_json FROM native_item_name ORDER BY source_id,item_id,language")]
        counts={g:dict(Counter(r["mapping_grade"] for r in records if r["source_id"]==g)) for g in EXPECTED}
        if counts!=EXPECTED or len(records)!=3291 or len(names)!=26655 or len({(r["source_id"],r["item_id"]) for r in records})!=len(records):
            raise ValueError("native inventory differs")
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent,prefix=".native-export-") as td:
        stage=Path(td)/"package";stage.mkdir()
        image_rows=[];seen=set()
        for r in records:
            grade=r["mapping_grade"];r["export_path"]=None
            if r["runtime_verified"]!=0:raise ValueError("unexpected runtime assertion")
            if grade not in GRADES:
                if grade!="placeholder" or r["relative_path"] is not None:raise ValueError("unmapped record has asset")
                continue
            if r["lookup_count"]!=1 or r["lookup_status"]!=GRADES[grade][1] or r["file_status"]=="quarantined_dimension":
                raise ValueError("lookup grade mismatch")
            rel=export_path(r["source_id"],r["version"],r["item_id"],grade)
            if rel in seen:raise ValueError("duplicate export path")
            seen.add(rel);src=safe_path(assets,r["relative_path"])
            if not src.is_file() or src.suffix.lower()!=".png" or src.stat().st_size!=r["byte_size"] or sha(src)!=r["sha256"]:
                raise ValueError("source PNG mismatch: "+str(src))
            with src.open("rb") as f:
                header=f.read(24)
            if header[:8]!=b"\x89PNG\r\n\x1a\n" or int.from_bytes(header[16:20],"big")!=r["width"] or int.from_bytes(header[20:24],"big")!=r["height"]:
                raise ValueError("PNG dimensions")
            dst=safe_path(stage,rel);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
            if sha(dst)!=r["sha256"]:raise ValueError("export hash")
            r["export_path"]=rel
            image_rows.append({k:r[k] for k in ("source_id","version","revision","item_id","icon_name","mapping_grade","runtime_verified","original_resource_path","relative_path","export_path","sha256","byte_size","width","height")})
        if len(image_rows)!=2647 or len(list(stage.rglob("*.png")))!=2647:raise ValueError("image coverage")
        write_jsonl(stage/"native-item-records.jsonl",records)
        write_jsonl(stage/"native-item-names.jsonl",names)
        write_jsonl(stage/"image-manifest.jsonl",image_rows)
        with (stage/"image-manifest.csv").open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(image_rows[0]));w.writeheader();w.writerows(image_rows)
        summary={"schema_version":1,"database_sha256":sha(database),"item_records":len(records),"name_records":len(names),"images":len(image_rows),
                 "grades":counts,"runtime_verified":False,"default_directory":"items/icon",
                 "candidate_directories":["candidates/zero-pad","candidates/placeholder"],
                 "metadata_sha256":{name:sha(stage/name) for name in ("native-item-records.jsonl","native-item-names.jsonl","image-manifest.jsonl","image-manifest.csv")}}
        (stage/"manifest.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        with (stage/"SHA256SUMS.txt").open("w",encoding="utf-8",newline="\n") as f:
            for p in sorted(stage.rglob("*")):
                if p.is_file() and p.name!="SHA256SUMS.txt":f.write(f"{sha(p)}  {p.relative_to(stage).as_posix()}\n")
        stage.rename(out)
    return summary
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("database","assets","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();print(json.dumps(export(a.database,a.assets,a.out),indent=2,ensure_ascii=False))
if __name__=="__main__":main()
