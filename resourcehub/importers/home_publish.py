"""Publish owner-authorized HOME image paths and extend the accepted V2 catalog."""
import argparse
import hashlib
import json
import shutil
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path
from resourcehub.importers.home_delta import audit, scan, git_head, HOME_REV, BASE_REV
from resourcehub.database.unified import safe_path, compact

def prepare(upstream, baseline, destination, database, out):
    source = upstream / "HomeImageResources"
    base = baseline / "image-assets/HOME/4.1.0"
    target = destination / "image-assets/HOME/4.1.0"
    if git_head(upstream) != HOME_REV or git_head(baseline) != BASE_REV:
        raise ValueError("unexpected pinned source or baseline")
    report = audit(source, base)
    if (report["source_paths"], report["baseline_paths"], report["missing_paths"]) != (10641,7484,3157):
        raise ValueError("unexpected HOME path counts")
    if report["counts"] != {"existing_content_alias":1116,"new_unique_payload":2028,"delta_content_alias":13}:
        raise ValueError("unexpected HOME content counts")
    src_rows, target_rows = scan(source), scan(target)
    if any(rel not in src_rows or src_rows[rel] != row for rel,row in target_rows.items()):
        raise ValueError("publication branch HOME drift")
    if not set(scan(base)).issubset(target_rows):
        raise ValueError("publication branch lost baseline files")
    out.mkdir(parents=True, exist_ok=False)
    for r in report["rows"]:
        rel = r["source_path"]
        dst = safe_path(target, rel)
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(safe_path(source, rel), dst)
    if scan(target) != src_rows:
        raise ValueError("published HOME inventory mismatch")
    report.update(source_revision=HOME_REV, baseline_revision=BASE_REV,
                  redistribution_status="owner_confirmed", publication_mode="all_original_paths")
    manifest = target / "_index/home_delta_publication.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    shutil.copyfile(manifest,out/"home-delta-manifest.json")
    db_out = out/"pokemon_resources_v2_home_complete.sqlite"
    shutil.copyfile(database,db_out)
    with closing(sqlite3.connect(db_out)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        assert db.execute("PRAGMA user_version").fetchone()[0]==2
        assert db.execute("SELECT value FROM catalog_meta WHERE key='full_asset_snapshot_commit'").fetchone()==(BASE_REV,)
        assert db.execute("SELECT COUNT(*) FROM asset_file").fetchone()[0]==63912
        assert db.execute("SELECT COUNT(*) FROM content_asset").fetchone()[0]==32478
        assert db.execute("SELECT revision FROM catalog_source WHERE id='HOME'").fetchone()==(HOME_REV,)
        old = dict(db.execute("SELECT source_path,sha256 FROM asset_file WHERE source_id='HOME'"))
        assert len(old)==7484 and all(src_rows[k]["sha256"]==v for k,v in old.items())
        for r in report["rows"]:
            rel,sha = r["source_path"],r["sha256"]
            content=(sha,r["byte_size"],r["width"],r["height"])
            db.execute("INSERT OR IGNORE INTO content_asset VALUES (?,?,?,?)",content)
            assert db.execute("SELECT sha256,byte_size,width,height FROM content_asset WHERE sha256=?",(sha,)).fetchone()==content
            # Archive classification is not a verified business mapping.
            category=r["category"]
            cur=db.execute("INSERT INTO asset_file(source_id,relative_path,source_path,sha256,category,usage,status) VALUES (?,?,?,?,?,?,?)",
                ("HOME","HOME/4.1.0/"+rel,rel,sha,category,"archive_image","archive_path_only"))
            db.execute("INSERT INTO resource_lookup(source_id,namespace,kind,business_key,variant,file_id,status,evidence,metadata) VALUES (?,?,?,?,?,?,?,?,?)",
                ("HOME","HOME.ArchivePath",category,rel,"",cur.lastrowid,"candidate","HOME delta verified SHA256; semantic ID not established",compact(r)))
        db.execute("INSERT INTO catalog_meta VALUES (?,?)",("home_delta_source_revision",HOME_REV))
        assert db.execute("SELECT COUNT(*) FROM asset_file WHERE source_id='HOME'").fetchone()[0]==10641
        assert db.execute("SELECT COUNT(*) FROM asset_file").fetchone()[0]==67069
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        counts={"files":67069,"home_paths":10641,
                "unique_content":db.execute("SELECT COUNT(*) FROM content_asset").fetchone()[0],
                "lookups":db.execute("SELECT COUNT(*) FROM resource_lookup").fetchone()[0]}
    (out/"database-summary.json").write_text(json.dumps(counts,indent=2)+"\n",encoding="utf-8")
    # Full HOME PNG package, not just a delta. Keep all original paths and explicit manifest.
    with zipfile.ZipFile(out/"HOME-4.1.0-images.zip","w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for rel in sorted(src_rows):
            z.write(safe_path(target,rel),"HOME/4.1.0/"+rel)
        z.write(manifest,"HOME/4.1.0/_index/home_delta_publication.json")
    with zipfile.ZipFile(out/"HOME-4.1.0-images.zip") as z:
        assert z.testzip() is None
        assert len(z.namelist())==10642
    with zipfile.ZipFile(out/"pokemon_resources_v2_home_complete.zip","w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        z.write(db_out,db_out.name)
        z.write(out/"database-summary.json","database-summary.json")
    db_out.unlink()
    with (out/"SHA256SUMS.txt").open("w",encoding="utf-8") as f:
        for p in sorted(out.iterdir()):
            if p.name!="SHA256SUMS.txt":
                h=hashlib.file_digest(p.open("rb"),"sha256").hexdigest()
                f.write(f"{h}  {p.name}\n")
    print(json.dumps(counts,indent=2))

def main():
    p=argparse.ArgumentParser()
    for name in ("upstream","baseline","destination","database","out"):
        p.add_argument("--"+name,required=True,type=Path)
    a=p.parse_args()
    prepare(a.upstream,a.baseline,a.destination,a.database,a.out)
if __name__=="__main__":
    main()
