"""Export standardized Pokopia index; optionally copy the canonical PNG tree."""
import argparse,csv,hashlib,json,sqlite3,shutil
from contextlib import closing
from pathlib import Path
from resourcehub.database.unified import safe_path
def run(database,assets,out,materialize=False):
    if out.exists():raise FileExistsError(out)
    out.mkdir(parents=True)
    with closing(sqlite3.connect(database.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        queries={
          "images":"SELECT s.canonical_path,s.native_label,s.category,f.relative_path,f.source_path,f.sha256 FROM pokopia_standard_image s JOIN asset_file f ON f.id=s.file_id ORDER BY s.canonical_path",
          "aliases":"SELECT a.namespace,a.business_key,a.variant,s.canonical_path,f.relative_path,a.evidence_grade,a.candidate,a.metadata_json FROM pokopia_image_alias a JOIN pokopia_standard_image s USING(file_id) JOIN asset_file f ON f.id=a.file_id ORDER BY a.namespace,a.business_key,a.variant,s.canonical_path",
          "item-coverage":"SELECT * FROM pokopia_item_image_coverage ORDER BY item_id",
          "portrait-alternatives":"SELECT p.portrait_id,p.source_oid,s.canonical_path,p.visual_mae,p.metadata_json FROM pokopia_portrait_alternative p JOIN pokopia_standard_image s USING(file_id) ORDER BY p.portrait_id,p.visual_mae,s.canonical_path"}
        if db.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='pokopia_native_variant'").fetchone()[0]:
            queries["native-variants"]="SELECT v.*,s.canonical_path FROM pokopia_native_variant v JOIN pokopia_standard_image s USING(file_id) ORDER BY v.texinfo_hash,v.record_index,v.g1t_hash"
        if db.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='pokopia_variant_db_group'").fetchone()[0]:
            queries["native-variant-db-groups"]="SELECT g.*,s.canonical_path FROM pokopia_variant_db_group g JOIN pokopia_standard_image s USING(file_id) ORDER BY g.db_sha256,g.object_oid,s.canonical_path"
        if db.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='pokopia_locale_db'").fetchone()[0]:
            queries["locale-databases"]="SELECT * FROM pokopia_locale_db ORDER BY locale"
            queries["localized-images"]="SELECT l.*,s.canonical_path FROM pokopia_localized_variant l JOIN pokopia_standard_image s USING(file_id) ORDER BY l.locale,l.texture_name,l.texinfo_hash,l.record_index,l.g1t_hash"
            queries["missing-locale-links"]="SELECT * FROM pokopia_locale_missing ORDER BY locale,texinfo_hash,record_index"
        counts={}
        for name,sql in queries.items():
            cur=db.execute(sql);rows=[dict(r) for r in cur]
            counts[name]=len(rows)
            with (out/(name+".csv")).open("w",encoding="utf-8",newline="") as f:
                w=csv.DictWriter(f,fieldnames=[c[0] for c in cur.description]);w.writeheader();w.writerows(rows)
            if name=="images" and materialize:
                for row in rows:
                    source=safe_path(assets,row["relative_path"])
                    target=out/"png"/row["canonical_path"]
                    target.parent.mkdir(parents=True,exist_ok=True)
                    if target.exists():raise FileExistsError(target)
                    if hashlib.sha256(source.read_bytes()).hexdigest()!=row["sha256"]:raise ValueError("source hash mismatch")
                    shutil.copyfile(source,target)
        (out/"manifest.json").write_text(json.dumps({"schema":5 if counts.get("locale-databases") else (4 if counts.get("native-variant-db-groups") else (3 if counts.get("native-variants") else (2 if counts["images"]==7099 else 1))),"counts":counts,"materialized":materialize,"note":"aliases distinguish original labels and candidate business IDs; no gameplay species identity inferred"},indent=2)+"\n",encoding="utf-8")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("database","assets","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--materialize",action="store_true");a=p.parse_args();run(a.database,a.assets,a.out,a.materialize)
