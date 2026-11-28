"""Acceptance checks on actual eight-source catalog, browser and resolver."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from resourcehub.browser import search
from resourcehub.resolver import ResourceResolver
from resourcehub.database.unified import safe_path

def run(database,assets,manifest):
    expected={"HOME","PKHEX","LGPE","SWSH","BDSP","LA","SV","ZA"}
    report=json.loads(manifest.read_text(encoding="utf-8"))
    assert report["total_files"]>=73065
    resolver=ResourceResolver(database,assets)
    with closing(sqlite3.connect(database.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        counts=dict(db.execute("SELECT source_id,COUNT(*) FROM asset_file GROUP BY source_id"))
        assert set(counts)==expected and counts==report["files"]
        assert counts["HOME"]==10641 and counts["LA"]>=2568 and counts["BDSP"]>=7116
        assert sum(counts.values())==report["total_files"]
        assert db.execute("SELECT value FROM catalog_meta WHERE key='eight_source_snapshot_commit'").fetchone()[0]==report["snapshot_commit"]
        for game in sorted(expected):
            page=search(db,game=game)
            assert page["total"]==counts[game] and 0<len(page["rows"])<=60
            for row in page["rows"][:3]:
                rel=db.execute("SELECT relative_path FROM asset_file WHERE id=?",(row["id"],)).fetchone()[0]
                assert safe_path(assets,rel).is_file()
        for game in ("LA","BDSP"):
            r=db.execute("SELECT namespace,kind,business_key,variant FROM resource_lookup WHERE source_id=? AND namespace=? AND status='candidate' LIMIT 1",(game,game+".ArchivePath")).fetchone()
            assert r is not None
            args=(game,*tuple(r))
            assert resolver.resolve(*args) is None
            hit=resolver.resolve(*args,allow_candidate=True)
            assert hit and hit["mapping_status"]=="candidate"
    print(json.dumps({"status":"passed","sources":sorted(expected),"files":counts,"candidate_gate":"passed","browser_pagination":"passed"},indent=2))

def main():
    p=argparse.ArgumentParser()
    for k in ("db","assets","manifest"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();run(a.db,a.assets,a.manifest)
if __name__=="__main__":main()
