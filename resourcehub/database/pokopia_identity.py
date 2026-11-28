"""Add native asset provenance and classification evidence without inventing gameplay IDs."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from resourcehub.database.unified import compact

REGISTRY="Pokemon/NativeRecoveryM25/m25_8_complete_native_629_kids_icon_source_index.csv"
CHAIN="Villagers/Native_2.0.1/M31/m31_5_canonical_628_two_hop_KIDS_asset_provenance.csv"
PORTRAITS="Villagers/Native_2.0.1/M25/m25_6_complete_378_villager_candidate_inventory.csv"
MATERIAL="Items/Native_2.0.1/native_material_candidate_crosswalk.csv"
RAW="Items/Native_2.0.1/native_item_raw_fields.csv"
PREFIX="UnPack/2.0.1/Resources/"
HEX8=re.compile(r"[0-9a-f]{8}")

def add_identity(db,root,files,csvrows):
    db.executescript("""
    CREATE TABLE pokopia_icon_source(
      source_oid TEXT PRIMARY KEY,wrapper_oid TEXT NOT NULL UNIQUE,
      owner_oid TEXT NOT NULL,array_slot INTEGER NOT NULL,g1t_hash TEXT NOT NULL,texinfo_hash TEXT NOT NULL,
      provenance_grade TEXT NOT NULL,record_json TEXT NOT NULL,
      UNIQUE(owner_oid,array_slot));
    CREATE TABLE pokopia_icon_source_file(
      source_oid TEXT NOT NULL REFERENCES pokopia_icon_source(source_oid),
      source_path TEXT NOT NULL,file_id INTEGER REFERENCES asset_file(id),
      PRIMARY KEY(source_oid,source_path));
    CREATE TABLE pokopia_portrait_reference(
      portrait_id INTEGER PRIMARY KEY,candidate_status TEXT NOT NULL,source_oid TEXT REFERENCES pokopia_icon_source(source_oid),
      source_path TEXT,file_id INTEGER REFERENCES asset_file(id),record_json TEXT NOT NULL);
    CREATE TABLE pokopia_item_raw_group(
      kind TEXT NOT NULL DEFAULT 'item' CHECK(kind='item'),item_id INTEGER PRIMARY KEY,
      raw_0x26 INTEGER NOT NULL CHECK(raw_0x26 BETWEEN 0 AND 255),
      raw_0x39 INTEGER NOT NULL CHECK(raw_0x39 BETWEEN 0 AND 255),
      raw_0x3a INTEGER NOT NULL CHECK(raw_0x3a BETWEEN 0 AND 255),
      material_reference INTEGER NOT NULL CHECK(material_reference IN (0,1)),
      evidence_grade TEXT NOT NULL,FOREIGN KEY(kind,item_id) REFERENCES pokopia_entity(kind,native_id));
    CREATE INDEX pokopia_item_raw_group_26 ON pokopia_item_raw_group(raw_0x26,item_id);
    CREATE INDEX pokopia_icon_wrapper ON pokopia_icon_source(wrapper_oid);
    """)
    for rel in (REGISTRY,CHAIN,PORTRAITS,MATERIAL,RAW):
        p=root/rel
        h=hashlib.sha256(p.read_bytes()).hexdigest()
        old=db.execute("SELECT sha256 FROM pokopia_evidence WHERE path=?",(PREFIX+rel,)).fetchone()
        if old is not None and old!=(h,):raise ValueError("evidence hash drift "+rel)
        db.execute("INSERT OR IGNORE INTO pokopia_evidence VALUES (?,?)",(PREFIX+rel,h))
    chains={}
    for row in csvrows(root/CHAIN):
        oid=row["first_hop_static_texture_source_oid"]
        assert oid not in chains and row["two_hop_source_byte_provenance_verified"]=="1"
        assert not row["native_species_ID_verified"] and not row["native_villager_ID_verified"]
        assert row["first_hop_static_texture_type_hash"]==row["second_hop_wrapped_IDOK_type_hash"]=="79991e79"
        assert row["second_hop_render_state_object_hash"]==row["verified_prior_M25_g1t_resource_file_hash"]
        assert row["second_hop_info_data_resource_hash"]==row["verified_prior_M25_texinfo_resource_file_hash"]
        chains[oid]=row
    assert len(chains)==628
    registry=set()
    for row in csvrows(root/REGISTRY):
        oid=row["source_oid"]; wrapper=row["target_texture_oid"]
        assert oid not in registry and all(HEX8.fullmatch(row[k]) for k in ("source_oid","target_texture_oid","original_owner_oid","g1t_hash","texinfo_hash"))
        assert not row["game_species_id_verified"] and not row["native_villager_id_verified"]
        c=chains.get(oid)
        if c:
            assert c["first_hop_wrap_object_OID"]==wrapper
            assert c["original_3543_array_index"]==row["original_array_index"]
            assert c["verified_prior_M25_g1t_resource_file_hash"]==row["g1t_hash"]
            assert c["verified_prior_M25_texinfo_resource_file_hash"]==row["texinfo_hash"]
        else:
            assert row["source_kind"]=="icon_poke_at_home_external_root_15_entry_table"
        grade="STATIC_TWO_HOP_SOURCE_BYTES" if c else "STATIC_EXTERNAL_ROOT_M25"
        db.execute("INSERT INTO pokopia_icon_source VALUES (?,?,?,?,?,?,?,?)",(oid,wrapper,row["original_owner_oid"],int(row["original_array_index"]),row["g1t_hash"],row["texinfo_hash"],grade,compact({"registry":row,"two_hop":c})))
        registry.add(oid)
        for path in sorted(set(row["original_png_candidates"].split(";"))):
            if not path:continue
            assert path.startswith(PREFIX)
            db.execute("INSERT INTO pokopia_icon_source_file VALUES (?,?,?)",(oid,path,files.get(path)))
    assert len(registry)==629 and set(chains)<=registry
    portrait_counts=Counter()
    for row in csvrows(root/PORTRAITS):
        pid=int(row["portrait_id_pokohex"]); oid=row["native_source_oid"] or None
        assert not row["runtime_villager_id_binding_verified"]
        path=row["source_qualified_png"] or None
        fid=files.get(path)
        if fid is not None:
            expected=row["source_qualified_png_sha256"]
            actual=db.execute("SELECT sha256 FROM asset_file WHERE id=?",(fid,)).fetchone()[0]
            assert not expected or actual==expected
        if oid and oid not in registry:
            raise ValueError("portrait OID outside registry: "+oid)
        db.execute("INSERT INTO pokopia_portrait_reference VALUES (?,?,?,?,?,?)",(pid,row["candidate_status"],oid,path,fid,compact(row)))
        portrait_counts[row["candidate_status"]]+=1
    assert db.execute("SELECT count(*) FROM pokopia_portrait_reference").fetchone()[0]==378
    material={}
    for row in csvrows(root/MATERIAL):
        iid=int(row["item_id"])
        assert iid not in material and row["native_enum_name_verified"]=="0" and row["native_983_consumer_link_verified"]=="0"
        material[iid]=row
    assert len(material)==50
    for row in csvrows(root/RAW):
        iid=int(row["item_id"]); group=int(row["category_candidate_u8_at_0x26"])
        secondary=int(row["group_raw_u8_at_0x39"]); tertiary=int(row["group_raw_u8_at_0x3a"])
        if iid in material:
            m=material[iid]
            assert int(m["raw_item_kind_candidate_u8_0x26"])==group
            assert int(m["raw_secondary_group_u8_0x39"])==secondary and int(m["raw_another_group_u8_0x3A"])==tertiary
        db.execute("INSERT INTO pokopia_item_raw_group(item_id,raw_0x26,raw_0x39,raw_0x3a,material_reference,evidence_grade) VALUES (?,?,?,?,?,?)",(iid,group,secondary,tertiary,int(iid in material),"RAW_NATIVE_FIELDS_PLUS_SECONDARY_REFERENCE" if iid in material else "RAW_NATIVE_FIELDS_ONLY"))
    assert db.execute("SELECT count(*) FROM pokopia_item_raw_group").fetchone()[0]==4600
    assert db.execute("SELECT count(*) FROM pokopia_item_raw_group WHERE raw_0x26=16").fetchone()[0]==48
    return {"icon_sources":629,"two_hop_provenance":628,
            "icon_sources_with_published_png":db.execute("SELECT count(DISTINCT source_oid) FROM pokopia_icon_source_file WHERE file_id IS NOT NULL").fetchone()[0],
            "unpublished_icon_paths":db.execute("SELECT count(*) FROM pokopia_icon_source_file WHERE file_id IS NULL").fetchone()[0],
            "portrait_references":378,"portrait_status":dict(portrait_counts),
            "portrait_references_with_published_png":db.execute("SELECT count(*) FROM pokopia_portrait_reference WHERE file_id IS NOT NULL").fetchone()[0],
            "raw_item_records":4600,"raw_group_16":48,"secondary_material_references":50,
            "verified_gameplay_species_bindings":0,"verified_gameplay_villager_bindings":0,"verified_official_material_enum":False}
