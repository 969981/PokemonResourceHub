"""Additive M39 source-qualified UI variant snapshot."""
import csv,hashlib,json
from pathlib import Path
from resourcehub.database.unified import safe_path,compact
PREFIX="POKOPIA/2.0.1/recovery-m39"
REV="7f5e411e5851f0a3ec65f20336408eff618e13e6"
EVIDENCE={
"native-variants.csv":"4e651b60181a12facfc969b222ea8fe6e39cd3223df4b93729e39bc08847e0a2",
"summary.json":"4da8fa25de49c34b6b8ff693204eae6f9c00aa53f5c01abee385e25add1be988",
"variant-plan-audit.csv":"74b7f1682e650430af568677368870b91b18ecde748c0d77acd9b29f47aafc2f"}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read_evidence(folder):
    for n,h in EVIDENCE.items():
        if digest(folder/n)!=h:raise ValueError("accepted evidence differs: "+n)
    with (folder/"native-variants.csv").open(encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
    assert len(rows)==330 and len({x["png_sha256"] for x in rows})==327
    assert len({(x["texinfo_hash"],x["record_index"]) for x in rows})==50
    assert len({(x["texinfo_hash"],x["record_index"],x["g1t_hash"]) for x in rows})==330
    for x in rows:
        assert x["png_path"] and x["locale"]=="UNKNOWN" and json.loads(x["typed_objects_json"])
    return rows
def add_variants(db,assets):
    db.executescript("""
    CREATE TABLE pokopia_native_variant(
      file_id INTEGER PRIMARY KEY REFERENCES asset_file(id),
      texinfo_hash TEXT NOT NULL,record_index INTEGER NOT NULL,g1t_hash TEXT NOT NULL,
      texture_name TEXT NOT NULL,locale TEXT NOT NULL CHECK(locale='UNKNOWN'),
      metadata_json TEXT NOT NULL,UNIQUE(texinfo_hash,record_index,g1t_hash));
    """)
    root=safe_path(assets,PREFIX)
    if not root.exists():return {"published":False,"paths":0}
    ev=read_evidence(root/"evidence")
    m=json.loads((root/"manifest.json").read_text())
    assert m["research_revision"]==REV and m["files"]==330 and m["evidence"]==EVIDENCE
    records=json.loads((root/"files.json").read_text())
    bypath={r["path"]:r for r in records}
    assert len(records)==len(bypath)==330
    assert {p.relative_to(root).as_posix() for p in (root/"png").rglob("*.png")}==set(bypath)
    before={x[0] for x in db.execute("SELECT sha256 FROM asset_file WHERE source_id='POKOPIA'")}
    for x in ev:
        rel="png/ui/"+Path(x["png_path"]).name
        r=bypath[rel];p=safe_path(root,rel)
        h=x["png_sha256"];assert digest(p)==h==r["sha256"] and p.stat().st_size==r["byte_size"]
        assert (r["width"],r["height"])==(int(x["crop_width"]),int(x["crop_height"]))
        asset=(h,r["byte_size"],r["width"],r["height"])
        db.execute("INSERT OR IGNORE INTO content_asset VALUES (?,?,?,?)",asset)
        assert db.execute("SELECT sha256,byte_size,width,height FROM content_asset WHERE sha256=?",(h,)).fetchone()==asset
        src="M39/"+rel
        fid=db.execute("INSERT INTO asset_file(source_id,relative_path,source_path,sha256,category,usage,status) VALUES (?,?,?,?,?,?,?)",
           ("POKOPIA",PREFIX+"/"+rel,src,h,"ui","native_texture","native_texture_candidate")).lastrowid
        db.execute("INSERT INTO resource_lookup(source_id,namespace,kind,business_key,variant,file_id,status,evidence,metadata) VALUES (?,?,?,?,?,?,?,?,?)",
           ("POKOPIA","POKOPIA.NativePath","ui",src,"",fid,"candidate","M39 exact typed native texture pair; locale unknown",compact(x)))
        db.execute("INSERT INTO pokopia_native_variant VALUES (?,?,?,?,?,?,?)",
           (fid,x["texinfo_hash"],int(x["record_index"]),x["g1t_hash"],x["texture_name"],"UNKNOWN",compact(x)))
    for n,h in EVIDENCE.items():db.execute("INSERT INTO pokopia_evidence VALUES (?,?)",("M39/"+n,h))
    return {"published":True,"paths":330,"distinct_content":327,"new_distinct_content":len({x["png_sha256"] for x in ev}-before),"sprite_records":50,"locale_bindings_verified":0,"revision":REV}
