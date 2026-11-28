"""HUB-079/086: extend an accepted HOME-complete V2 database from pinned public packages."""
import argparse
import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile
from resourcehub.database.unified import safe_path,compact
from resourcehub.importers.authorized_images import verify, REVISIONS, VERSIONS

from resourcehub.importers import supplemental_images  # registers pinned supplemental source specs

HOME_COMMIT="1ca22bf29704fff7f779eca3c31f340a3cac1302"
BASE_COMMIT="c0addc5840a3cf21c9199ecb6ee1c9ea718189c0"

def ingest(db,root,game,group):
    prefix=game+"/"+VERSIONS[game]
    folder=safe_path(root,prefix+"/"+group)
    m=verify(folder)
    if m["game"]!=game:raise ValueError("wrong package identity")
    identity=(game,VERSIONS[game],REVISIONS[game],prefix)
    db.execute("INSERT OR IGNORE INTO catalog_source VALUES (?,?,?,?)",identity)
    if db.execute("SELECT * FROM catalog_source WHERE id=?",(game,)).fetchone()!=identity:raise ValueError("source identity drift")
    db.execute("INSERT INTO modern_package VALUES (?,?,?,?,?)",(game,group,m["source_revision"],m["files"],compact(m)))
    for r in json.loads((folder/"files.json").read_text(encoding="utf-8")):
        content=(r["sha256"],r["byte_size"],r["width"],r["height"])
        db.execute("INSERT OR IGNORE INTO content_asset VALUES (?,?,?,?)",content)
        if db.execute("SELECT sha256,byte_size,width,height FROM content_asset WHERE sha256=?",(r["sha256"],)).fetchone()!=content:raise ValueError("metadata conflict")
        source_path=group+"/"+r["path"]
        # Explicit native container identity, no numeric business-ID equivalence.
        kind="archive_image"
        if game=="LA":
            kind={"res_pokemon":"pokemon","res_item":"item","icon_ball":"ball","icon_type":"type","icon_sick":"status","icon_language":"language"}.get(r["source_path"].split("/")[0],"ui")
        cur=db.execute("INSERT INTO asset_file(source_id,relative_path,source_path,sha256,category,usage,status) VALUES (?,?,?,?,?,?,?)",(game,prefix+"/"+source_path,source_path,r["sha256"],kind,"archive_image","native_texture_candidate"))
        ns=game+".ArchivePath"
        db.execute("INSERT INTO resource_lookup(source_id,namespace,kind,business_key,variant,file_id,status,evidence,metadata) VALUES (?,?,?,?,?,?,?,?,?)",(game,ns,kind,source_path,"",cur.lastrowid,"candidate","validated PNG and pinned native source; semantic selector not established",compact(r)))
        db.execute("INSERT INTO modern_evidence(file_id,namespace,business_key,variant,record) VALUES (?,?,?,?,?)",(cur.lastrowid,ns,source_path,"",compact(r)))
    return m

def build(base,checkout,commit,out):
    import subprocess
    checkout=Path(checkout).resolve()
    actual=subprocess.check_output(["git","-C",str(checkout),"rev-parse","HEAD"],text=True).strip()
    if actual!=commit or len(commit)!=40:raise ValueError("snapshot commit mismatch")
    root=safe_path(checkout,"image-assets")
    out=Path(out).resolve()
    if out.exists():raise FileExistsError(out)
    out.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=out.parent,suffix=".sqlite",delete=False) as f:tmp=Path(f.name)
    try:
        shutil.copyfile(base,tmp)
        with closing(sqlite3.connect(tmp)) as db,db:
            db.execute("PRAGMA foreign_keys=ON")
            assert db.execute("PRAGMA user_version").fetchone()[0]==2
            assert db.execute("SELECT value FROM catalog_meta WHERE key='full_asset_snapshot_commit'").fetchone()==(BASE_COMMIT,)
            assert db.execute("SELECT COUNT(*) FROM asset_file").fetchone()[0]==67069
            assert db.execute("SELECT COUNT(*) FROM asset_file WHERE source_id='HOME'").fetchone()[0]==10641
            # Verify all baseline bytes against the new snapshot; no silent source loss.
            for rel,sha,size in db.execute("SELECT f.relative_path,f.sha256,a.byte_size FROM asset_file f JOIN content_asset a USING(sha256)"):
                p=safe_path(root,rel)
                if not p.is_file() or p.stat().st_size!=size:raise ValueError("baseline missing "+rel)
                with p.open("rb") as f:
                    if hashlib.file_digest(f,"sha256").hexdigest()!=sha:raise ValueError("baseline drift "+rel)
            packages=[ingest(db,root,"LA","business-images"),ingest(db,root,"BDSP","auxiliary")]
            for game in ("SWSH","LGPE"):
                if (root/game/VERSIONS[game]/"auxiliary"/"manifest.json").is_file():
                    packages.append(ingest(db,root,game,"auxiliary"))
            expected={"HOME","PKHEX","LGPE","SWSH","BDSP","LA","SV","ZA"}
            counts=dict(db.execute("SELECT source_id,COUNT(*) FROM asset_file GROUP BY source_id"))
            assert set(counts)==expected and sum(counts.values())==67069+sum(m["files"] for m in packages)
            db.execute("INSERT INTO catalog_meta VALUES (?,?)",("eight_source_snapshot_commit",commit))
            assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            report=dict(schema_version=2,snapshot_commit=commit,files=counts,total_files=sum(counts.values()),unique_content=db.execute("SELECT COUNT(*) FROM content_asset").fetchone()[0],lookup_rows=db.execute("SELECT COUNT(*) FROM resource_lookup").fetchone()[0],packages=packages,coverage_status="eight_sources_present_targeted_partial_exports")
        tmp.replace(out)
        return report
    finally:tmp.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base",required=True,type=Path);p.add_argument("--checkout",required=True,type=Path)
    p.add_argument("--commit",required=True);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    print(json.dumps(build(a.base,a.checkout,a.commit,a.out),ensure_ascii=False,indent=2))
if __name__=="__main__":main()
