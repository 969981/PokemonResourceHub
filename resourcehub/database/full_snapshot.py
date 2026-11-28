"""Build final seven-source catalog from an explicitly pinned completed Git snapshot."""
import argparse,json,sqlite3,subprocess
from contextlib import closing
from pathlib import Path
from resourcehub.database.modern import extend,verify_package,package_specs,digest
from resourcehub.database.unified import safe_path,load

def build(database,checkout,commit,output):
    database,checkout=Path(database).resolve(),Path(checkout).resolve()
    if len(commit)!=40 or any(c not in "0123456789abcdef" for c in commit): raise ValueError("full 40-character Git commit required")
    actual=subprocess.check_output(["git","-C",str(checkout),"rev-parse","HEAD"],text=True).strip()
    if actual!=commit: raise ValueError("final image snapshot commit mismatch")
    if subprocess.check_output(["git","-C",str(checkout),"status","--porcelain","--untracked-files=all"],text=True).strip(): raise ValueError("snapshot checkout must be clean")
    root=safe_path(checkout,"image-assets")
    # Reverify that the original 14,889 files have not changed in the newer snapshot.
    with closing(sqlite3.connect(database.as_uri()+"?mode=ro",uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0]!=2: raise ValueError("expected V2 base")
        original=list(db.execute("SELECT relative_path,sha256,byte_size FROM resolved_resource GROUP BY relative_path,sha256,byte_size"))
        base_files=list(db.execute("SELECT f.relative_path,f.sha256,a.byte_size FROM asset_file f JOIN content_asset a USING(sha256)"))
        if len(base_files)!=14889 or len({x[0] for x in base_files})!=14889: raise ValueError("unexpected base file inventory")
        if set(original)-set(base_files): raise ValueError("base lookup inventory mismatch")
        for rel,sha,size in base_files:
            p=safe_path(root,rel)
            if not p.is_file() or p.stat().st_size!=size or digest(p)!=sha: raise ValueError("base snapshot drift: "+rel)
    specs=package_specs()
    report=load(root/"modern-manifest.json")
    expected={(g,group) for g,s in specs.items() for group in s["groups"]}
    declared={(m["game"],m["group"]):m for m in report["packages"]}
    if len(declared)!=len(report["packages"]) or set(declared)!=expected: raise ValueError("incomplete or duplicate final package list")
    for (g,group),m in declared.items():
        folder=root/g/specs[g]["version"]/group
        actual_manifest,_,_=verify_package(folder,specs)
        if actual_manifest!=m: raise ValueError("final package manifest mismatch")
    if sum(m["files"] for m in declared.values())!=report["total_files"]: raise ValueError("final manifest count mismatch")
    result=extend(database,root,output)
    with closing(sqlite3.connect(output)) as db,db:
        db.execute("INSERT INTO catalog_meta VALUES ('full_asset_snapshot_commit',?)",(commit,))
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok": raise ValueError("final database integrity")
    return {**result,"full_asset_snapshot_commit":commit,"snapshot_status":"complete_seven_source"}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--db",required=True);p.add_argument("--snapshot",required=True);p.add_argument("--commit",required=True);p.add_argument("--out",required=True)
    a=p.parse_args()
    print(json.dumps(build(a.db,a.snapshot,a.commit,a.out),indent=2,ensure_ascii=False))
if __name__=="__main__":main()
