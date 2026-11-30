"""Additive M40 source-qualified UI variant snapshot."""
import csv,hashlib,json
from pathlib import Path
from resourcehub.database.unified import safe_path,compact
PREFIX="POKOPIA/2.0.1/recovery-m40"
REV="8bb7452c75dc8345bebef0246eeee256e6aa2a0b"
EVIDENCE={
"native-variants.csv":"dfc7c2468cb977d2773bb8298aadc3cf16b0c71445033d2890bd242e6452efaf",
"summary.json":"78dce64935575105c217dfbf497ec3f1ffc3ea8443f5803a26d947df4d608495",
"variant-plan-audit.csv":"07cdf097f2c868493898051aeaf4c0c8550819a0713f6ffc0c139d9a333fe7c2",
"variant-db-groups.csv":"ba4383fac49bc8d1f5ea04a4d158302136553acd91773f2a7a897292ba3cccaa",
"variant-db-group-summary.json":"cc31342f7d11dd5449c3127c8f3c6288b5d91610e13c019be63b165dada1e5a3"}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read_evidence(folder):
    for n,h in EVIDENCE.items():
        if digest(folder/n)!=h:raise ValueError("accepted evidence differs: "+n)
    with (folder/"native-variants.csv").open(encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
    assert len(rows)==96 and len({x["png_sha256"] for x in rows})==96
    assert len({(x["texinfo_hash"],x["record_index"]) for x in rows})==48
    assert len({(x["texinfo_hash"],x["record_index"],x["g1t_hash"]) for x in rows})==96
    for x in rows:
        assert x["png_path"] and x["locale"]=="UNKNOWN" and json.loads(x["typed_objects_json"])
    return rows
def add_remaining_variants(db,assets):
    db.executescript("""
    CREATE TABLE pokopia_variant_db_group(
      file_id INTEGER NOT NULL REFERENCES pokopia_native_variant(file_id),
      db_sha256 TEXT NOT NULL,db_path TEXT NOT NULL,object_oid TEXT NOT NULL,
      native_locale TEXT NOT NULL CHECK(native_locale='UNKNOWN'),
      PRIMARY KEY(file_id,db_sha256,object_oid));
    """)
    root=safe_path(assets,PREFIX)
    if not root.exists():return {"published":False,"paths":0}
    assert db.execute("SELECT count(*) FROM pokopia_native_variant").fetchone()[0]==330
    ev=read_evidence(root/"evidence")
    m=json.loads((root/"manifest.json").read_text())
    assert m["research_revision"]==REV and m["files"]==96 and m["evidence"]==EVIDENCE
    records=json.loads((root/"files.json").read_text())
    bypath={r["path"]:r for r in records}
    assert len(records)==len(bypath)==96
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
        src="M40/"+rel
        fid=db.execute("INSERT INTO asset_file(source_id,relative_path,source_path,sha256,category,usage,status) VALUES (?,?,?,?,?,?,?)",
           ("POKOPIA",PREFIX+"/"+rel,src,h,"ui","native_texture","native_texture_candidate")).lastrowid
        db.execute("INSERT INTO resource_lookup(source_id,namespace,kind,business_key,variant,file_id,status,evidence,metadata) VALUES (?,?,?,?,?,?,?,?,?)",
           ("POKOPIA","POKOPIA.NativePath","ui",src,"",fid,"candidate","M40 exact typed native texture pair; locale unknown",compact(x)))
        db.execute("INSERT INTO pokopia_native_variant VALUES (?,?,?,?,?,?,?)",
           (fid,x["texinfo_hash"],int(x["record_index"]),x["g1t_hash"],x["texture_name"],"UNKNOWN",compact(x)))
    for n,h in EVIDENCE.items():db.execute("INSERT INTO pokopia_evidence VALUES (?,?)",("M40/"+n,h))
    assert db.execute("SELECT count(*) FROM pokopia_native_variant").fetchone()[0]==426
    assert db.execute("SELECT count(*) FROM (SELECT DISTINCT texinfo_hash,record_index FROM pokopia_native_variant)").fetchone()[0]==50
    assert db.execute("SELECT count(DISTINCT f.sha256) FROM pokopia_native_variant v JOIN asset_file f ON f.id=v.file_id").fetchone()[0]==420
    # Check cumulative grouping against each source-qualified object in the immutable M39/M40 rows.
    expected=set()
    for fid,th,idx,gh,meta in db.execute("SELECT file_id,texinfo_hash,record_index,g1t_hash,metadata_json FROM pokopia_native_variant"):
        for o in json.loads(json.loads(meta)["typed_objects_json"]):
            expected.add((fid,o["db_sha256"],o["path"],o["oid"]))
    with (root/"evidence/variant-db-groups.csv").open(encoding="utf-8-sig",newline="") as f:
        groups=list(csv.DictReader(f))
    actual=set()
    for g in groups:
        row=db.execute("SELECT v.file_id,f.sha256,v.texture_name FROM pokopia_native_variant v JOIN asset_file f ON f.id=v.file_id WHERE v.texinfo_hash=? AND v.record_index=? AND v.g1t_hash=?",(g["texinfo_hash"],int(g["record_index"]),g["g1t_hash"])).fetchone()
        assert row and row[1]==g["png_sha256"] and row[2]==g["texture_name"] and g["native_locale"]=="UNKNOWN"
        actual.add((row[0],g["db_sha256"],g["db_path"],g["object_oid"]))
    assert actual==expected and len(actual)==len(groups)
    assert len({x[1] for x in actual})==9 and len({x[0] for x in actual})==426
    db.executemany("INSERT INTO pokopia_variant_db_group VALUES (?,?,?,?, 'UNKNOWN')",sorted(actual))
    return {"published":True,"paths":96,"distinct_content":96,"new_distinct_content":len({x["png_sha256"] for x in ev}-before),"sprite_records":48,"cumulative_variants":426,"cumulative_distinct_contents":420,"native_db_groups":9,"group_links":len(actual),"locale_bindings_verified":0,"revision":REV}
