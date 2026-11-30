"""Additive Pokopia image naming and searchable candidate mappings."""
import csv,hashlib,json,re
from pathlib import Path,PurePosixPath
from collections import Counter
from resourcehub.database.unified import compact,safe_path

SOURCE="POKOPIA"
DOSSIER="Villagers/Native_2.0.1/M25/m25_9_nine_ambiguous_native_array_slot_dossier.csv"
PREFIX="UnPack/2.0.1/Resources/"
def native_label(path):
    # Keep the original label; only remove exporter metadata after '__'.
    return PurePosixPath(path).stem.split("__",1)[0]
def segment(s):
    return re.sub(r"[^a-zA-Z0-9_.-]","_",s).strip(".") or "_"
def add_standard(db,root,files,csvrows):
    db.executescript("""
    CREATE TABLE pokopia_image_alias(
      namespace TEXT NOT NULL,business_key TEXT NOT NULL,variant TEXT NOT NULL,
      file_id INTEGER NOT NULL REFERENCES asset_file(id),evidence_grade TEXT NOT NULL,
      candidate INTEGER NOT NULL CHECK(candidate IN(0,1)),metadata_json TEXT NOT NULL,
      PRIMARY KEY(namespace,business_key,variant,file_id));
    CREATE INDEX pokopia_image_alias_file ON pokopia_image_alias(file_id);
    CREATE TABLE pokopia_standard_image(
      file_id INTEGER PRIMARY KEY REFERENCES asset_file(id),canonical_path TEXT NOT NULL UNIQUE,
      native_label TEXT NOT NULL,category TEXT NOT NULL);
    CREATE TABLE pokopia_portrait_alternative(
      portrait_id INTEGER NOT NULL REFERENCES pokopia_portrait_reference(portrait_id),
      source_oid TEXT NOT NULL REFERENCES pokopia_icon_source(source_oid),
      file_id INTEGER NOT NULL REFERENCES asset_file(id),
      visual_mae REAL NOT NULL,metadata_json TEXT NOT NULL,
      PRIMARY KEY(portrait_id,source_oid,file_id));
    CREATE VIEW pokopia_item_image_coverage AS
      SELECT e.native_id AS item_id,n.text AS name_zhs,g.raw_0x26,g.material_reference,
        (SELECT count(*) FROM pokopia_image_alias a WHERE a.namespace='item_id' AND a.business_key=CAST(e.native_id AS TEXT)) AS image_candidates
      FROM pokopia_entity e JOIN pokopia_item_raw_group g ON g.item_id=e.native_id
      LEFT JOIN pokopia_name n ON n.kind=e.kind AND n.native_id=e.native_id AND n.locale='zhs' WHERE e.kind='item';
    """)
    def alias(ns,key,variant,fid,grade,candidate,metadata):
        db.execute("INSERT OR IGNORE INTO pokopia_image_alias VALUES (?,?,?,?,?,?,?)",(ns,str(key),variant,fid,grade,int(candidate),compact(metadata)))
    rows=db.execute("SELECT id,category,source_path,sha256 FROM asset_file WHERE source_id=? ORDER BY source_path",(SOURCE,)).fetchall()
    paths=set()
    for fid,cat,src,sha in rows:
        label=native_label(src)
        # Stable unique path, preserving human-readable source label and source-path identity.
        token=hashlib.sha256(src.encode()).hexdigest()[:16]
        canonical=f"{cat}/{segment(label)}--{token}.png"
        if canonical.casefold() in paths:raise ValueError("case-folded alias collision")
        paths.add(canonical.casefold())
        db.execute("INSERT INTO pokopia_standard_image VALUES (?,?,?,?)",(fid,canonical,label,cat))
        alias("native_label",label,cat,fid,"ORIGINAL_EXPORT_LABEL_NOT_GAME_ID",False,{"source_path":src})
        alias("canonical_path",canonical,"",fid,"PINNED_NATIVE_FILE_PATH",False,{})
    for oid,src,fid,grade in db.execute("SELECT f.source_oid,f.source_path,f.file_id,s.provenance_grade FROM pokopia_icon_source_file f JOIN pokopia_icon_source s USING(source_oid) WHERE f.file_id IS NOT NULL"):
        label=native_label(src)
        alias("source_oid",oid,label,fid,grade,False,{})
        # Parse the original texture tokens as filename hints only, never a National Dex mapping.
        m=re.fullmatch(r"icon_poke_(uni_)?(\d{4})_(\d{2})_(\d{2})_(\d{2})(.*)",label)
        if m:
            key=m.group(2);variant=label
            alias("pokemon_label_number",key,variant,fid,"NATIVE_FILENAME_TOKEN_NOT_GAME_SPECIES_ID",True,{"tokens":list(m.groups())})
    for fid,dbsha,oid,owner,slot in db.execute("SELECT file_id,db_sha256,source_oid,owner_oid,array_slot FROM pokopia_mounted_icon"):
        label=db.execute("SELECT native_label FROM pokopia_standard_image WHERE file_id=?",(fid,)).fetchone()[0]
        alias("mounted_source_oid",dbsha+"/"+oid,label,fid,"M37_EXACT_TYPED_OBJECT_SLOT",False,{"owner_oid":owner,"slot":slot})
        m=re.fullmatch(r"icon_poke_(uni_)?(\d{4})_(\d{2})_(\d{2})_(\d{2})(.*)",label)
        if m:alias("pokemon_label_number",m.group(2),label,fid,"NATIVE_FILENAME_TOKEN_NOT_GAME_SPECIES_ID",True,{"tokens":list(m.groups())})
    for fid,th,idx,gh,label,src in db.execute("SELECT v.file_id,v.texinfo_hash,v.record_index,v.g1t_hash,v.texture_name,f.source_path FROM pokopia_native_variant v JOIN asset_file f ON f.id=v.file_id"):
        alias("native_variant",th+"/"+str(idx),gh,fid,("M40_EXACT_TYPED_PAIR_LOCALE_UNKNOWN" if src.startswith("M40/") else "M39_EXACT_TYPED_PAIR_LOCALE_UNKNOWN"),False,{"texture_name":label,"locale":"UNKNOWN"})
    for fid,h,oid in db.execute("SELECT file_id,db_sha256,object_oid FROM pokopia_variant_db_group"):
        alias("native_variant_db",h,oid,fid,"EXACT_NATIVE_DB_OBJECT_LOCALE_UNKNOWN",False,{"locale":"UNKNOWN"})
    for fid,l,label,th,idx,gh,dbsha,grade in db.execute("SELECT file_id,locale,texture_name,texinfo_hash,record_index,g1t_hash,db_sha256,evidence_grade FROM pokopia_localized_variant"):
        alias("localized_image",l+"/"+label,th+"/"+str(idx)+"/"+gh,fid,grade,False,{"locale":l,"db_sha256":dbsha,"runtime_language_enum_verified":False})
        alias("native_variant_locale",l+"/"+th+"/"+str(idx),gh,fid,grade,False,{"locale":l,"db_sha256":dbsha,"runtime_language_enum_verified":False})
    for key,variant,fid,grade,meta in db.execute("SELECT business_key,variant,file_id,evidence,metadata FROM resource_lookup WHERE source_id=? AND namespace='POKOPIA.ItemID'",(SOURCE,)):
        alias("item_id",key,variant,fid,grade,True,json.loads(meta))
        group=db.execute("SELECT raw_0x26 FROM pokopia_item_raw_group WHERE item_id=?",(int(key),)).fetchone()[0]
        alias("item_raw_group",str(group),f"{int(key):04d}/{variant}",fid,"RAW_GROUP_WITH_CANDIDATE_ITEM_IMAGE",True,{"item_id":int(key)})
    for pid,oid,fid,grade in db.execute("SELECT portrait_id,source_oid,file_id,candidate_status FROM pokopia_portrait_reference WHERE file_id IS NOT NULL"):
        alias("portrait_reference",pid,"visual",fid,grade,True,{"source_oid":oid})
    for kind,ref,fid,grade,meta in db.execute("SELECT kind,reference_id,file_id,evidence_grade,metadata_json FROM pokopia_reference WHERE kind IN('skill','reaction')"):
        row=json.loads(meta)
        alias(kind+"_reference",ref,"visual",fid,grade,True,row)
        for token in re.split(r"[;|, ]+",row.get("reference_game_ids_from_pokohex","")):
            if token.isdecimal() and db.execute("SELECT 1 FROM pokopia_entity WHERE kind=? AND native_id=?",(kind,int(token))).fetchone():
                alias(kind+"_id",int(token),"reference_visual",fid,"SECONDARY_GAME_ID_AND_VISUAL_CANDIDATE",True,{"reference_id":ref})
    p=root/DOSSIER
    h=hashlib.sha256(p.read_bytes()).hexdigest()
    old=db.execute("SELECT sha256 FROM pokopia_evidence WHERE path=?",(PREFIX+DOSSIER,)).fetchone()
    if old and old!=(h,):raise ValueError("dossier hash mismatch")
    db.execute("INSERT OR IGNORE INTO pokopia_evidence VALUES (?,?)",(PREFIX+DOSSIER,h))
    cnt=Counter()
    for row in csvrows(p):
        pid=int(row["reference_pokohex_portrait_id"]);oid=row["source_oid"];src=row["native_source_png"]
        assert not row["native_identity_binding_verified"]
        match=db.execute("SELECT owner_oid,array_slot,wrapper_oid,g1t_hash,texinfo_hash FROM pokopia_icon_source WHERE source_oid=?",(oid,)).fetchone()
        assert match==(row["original_icon_array_owner_oid"],int(row["original_icon_array_index"]),row["target_texture_oid"],row["native_g1t_hash"],row["native_texinfo_hash"])
        fid=files[src]
        assert db.execute("SELECT 1 FROM pokopia_icon_source_file WHERE source_oid=? AND file_id=?",(oid,fid)).fetchone()
        db.execute("INSERT INTO pokopia_portrait_alternative VALUES (?,?,?,?,?)",(pid,oid,fid,float(row["visual_mae_32px"]),compact(row)))
        alias("portrait_reference",pid,"ambiguous/"+oid,fid,"MULTIPLE_VISUAL_CANDIDATES_NOT_GAME_ID",True,{"source_oid":oid,"visual_mae":float(row["visual_mae_32px"])})
        cnt[pid]+=1
    assert len(cnt)==9 and sum(cnt.values())==54 and set(cnt.values())=={6}
    assert len(rows)-db.execute('SELECT count(*) FROM pokopia_native_variant').fetchone()[0] in (6545,7099) and db.execute("SELECT count(*) FROM pokopia_standard_image").fetchone()[0]==len(rows)
    assert db.execute("SELECT count(*) FROM pokopia_image_alias WHERE namespace='item_id'").fetchone()[0]==1619
    assert db.execute("SELECT count(DISTINCT business_key) FROM pokopia_image_alias WHERE namespace='item_id'").fetchone()[0]==1615
    assert db.execute("SELECT count(*) FROM pokopia_image_alias WHERE candidate=0 AND namespace NOT IN ('native_label','canonical_path','source_oid','mounted_source_oid','native_variant','native_variant_db','localized_image','native_variant_locale')").fetchone()[0]==0
    return {"standard_image_paths":len(rows),"alias_counts":dict(db.execute("SELECT namespace,count(*) FROM pokopia_image_alias GROUP BY namespace")),"ambiguous_portraits":len(cnt),"ambiguous_candidate_rows":sum(cnt.values()),"item_records_with_image_candidates":db.execute("SELECT count(*) FROM pokopia_item_image_coverage WHERE image_candidates>0").fetchone()[0],"named_items_missing_images":db.execute("SELECT count(*) FROM pokopia_item_image_coverage WHERE image_candidates=0 AND name_zhs NOT IN ('','(Empty)')").fetchone()[0],"runtime_game_identity_verified":False}
