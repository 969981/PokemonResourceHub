"""Verified additive M36/M37 snapshot; preserve original 6545 paths."""
import csv,hashlib,json
from pathlib import Path
from resourcehub.database.unified import safe_path,compact
PREFIX="POKOPIA/2.0.1/recovery-m36"
REV="d85e429a0faedb0f9f8be476db7d1a9932371dd5"
EVIDENCE={
"recovered-images.csv":"dfc1e41f522d13bc172b17fff3c8c40430609cdcf38b5dd239701c88a301ac74",
"typed-image-bindings.csv":"95a48216d3720406b83486607cc2b39fc2e5bed125f76a73906f1ffd344067b5",
"typed-owner-slot-graph.csv":"edaf73e3081d9bed4c02ebaa478a12ef501cb448ff79ee5765216b5a4fa2b57d",
"recovered-62-portrait-evidence.csv":"0d4fd6901dfb843779fce94aa9bdeb7b13eede04e4aa6b858b894f30bac119d4"}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def evidence(folder):
    result={}
    for n,h in EVIDENCE.items():
        p=folder/n
        assert digest(p)==h,n
        with p.open(encoding="utf-8-sig",newline="") as f:result[n]=list(csv.DictReader(f))
    return result
def add_recovery(db,assets):
    db.executescript("""
    CREATE TABLE pokopia_mounted_icon(file_id INTEGER PRIMARY KEY REFERENCES asset_file(id),
       db_sha256 TEXT NOT NULL,db_path TEXT NOT NULL,source_oid TEXT NOT NULL,wrapper_oid TEXT NOT NULL,
       owner_oid TEXT NOT NULL,array_slot INTEGER NOT NULL,raw_key TEXT NOT NULL,
       texinfo_hash TEXT NOT NULL,g1t_hash TEXT NOT NULL,metadata_json TEXT NOT NULL,
       UNIQUE(db_sha256,owner_oid,array_slot));
    CREATE TABLE pokopia_recovered_portrait(portrait_id INTEGER PRIMARY KEY REFERENCES pokopia_portrait_reference(portrait_id),
       file_id INTEGER NOT NULL REFERENCES pokopia_mounted_icon(file_id),portrait_file_id INTEGER NOT NULL REFERENCES asset_file(id),
       mae REAL NOT NULL,runner_up_gap REAL NOT NULL,metadata_json TEXT NOT NULL);
    """)
    folder=safe_path(assets,PREFIX)
    if not folder.exists():return {"paths":0,"published":False}
    ev=evidence(folder/"evidence")
    m=json.loads((folder/"manifest.json").read_text())
    rec=json.loads((folder/"files.json").read_text())
    assert m["research_revision"]==REV and len(rec)==m["files"]==554
    assert {p.relative_to(folder).as_posix() for p in (folder/"png").rglob("*.png")}=={r["path"] for r in rec}
    orig={x["png_sha256"]:x for x in ev["recovered-images.csv"]}
    graph={x["png_sha256"]:x for x in ev["typed-owner-slot-graph.csv"]}
    typed={x["png_sha256"]:x for x in ev["typed-image-bindings.csv"]}
    portraits={int(x["portrait_reference_id"]):x for x in ev["recovered-62-portrait-evidence.csv"]}
    assert len(orig)==492 and len(graph)==len(typed)==124 and set(portraits)==set(range(317,379))
    before={x[0] for x in db.execute("SELECT sha256 FROM asset_file WHERE source_id='POKOPIA'")}
    assert len(set(orig)&before)==5
    fids={};pfids={}
    for r in rec:
        p=safe_path(folder,r["path"]);h=r["sha256"];o=orig[h];cat=r["category"];src="M36/"+r["path"]
        assert p.stat().st_size==r["byte_size"] and digest(p)==h
        assert (r["width"],r["height"])==(int(o["crop_width"]),int(o["crop_height"]))
        if cat=="villager":
            pid=int(r["portrait_id"]);assert portraits[pid]["png_sha256"]==h and pid not in pfids
        else:assert cat==("pokemon" if o["source_kind"]=="pokemon" else "ui") and h not in fids
        asset=(h,r["byte_size"],r["width"],r["height"])
        db.execute("INSERT OR IGNORE INTO content_asset VALUES (?,?,?,?)",asset)
        assert db.execute("SELECT sha256,byte_size,width,height FROM content_asset WHERE sha256=?",(h,)).fetchone()==asset
        fid=db.execute("INSERT INTO asset_file(source_id,relative_path,source_path,sha256,category,usage,status) VALUES (?,?,?,?,?,?,?)",
           ("POKOPIA",PREFIX+"/"+r["path"],src,h,cat,"native_texture","native_texture_candidate")).lastrowid
        db.execute("INSERT INTO resource_lookup(source_id,namespace,kind,business_key,variant,file_id,status,evidence,metadata) VALUES (?,?,?,?,?,?,?,?,?)",
           ("POKOPIA","POKOPIA.NativePath",cat,src,"",fid,"candidate","M36 original source and crop",compact(o)))
        if cat=="villager":pfids[pid]=fid
        else:fids[h]=fid
    assert set(fids)==set(orig) and set(pfids)==set(portraits)
    for h,g in graph.items():
        t=typed[h];o=orig[h]
        assert t["status"]=="EXACT_TYPED_OBJECT_PAIR" and g["gameplay_identity_verified"]=="False"
        assert g["texture_object_oid"]==t["typed_object_oid"] and g["objdb_file"]==t["objdb_file"]
        assert g["g1t_hash"]==o["g1t_hash"] and g["texinfo_hash"]==o["texinfo_hash"]
        db.execute("INSERT INTO pokopia_mounted_icon VALUES (?,?,?,?,?,?,?,?,?,?,?)",(fids[h],g["objdb_sha256"],g["objdb_file"],g["source_oid"],g["texture_object_oid"],g["owner_oid"],int(g["slot"]),g["raw_key"],g["texinfo_hash"],g["g1t_hash"],compact({"typed":t,"graph":g,"recovery":o})))
    for pid,x in portraits.items():
        h=x["png_sha256"];fid=pfids[pid]
        assert x["gameplay_id_verified"]=="0" and x["typed_texture_pair_verified"]==x["typed_owner_slot_verified"]=="1"
        assert float(x["mae"])<=.015 and float(x["best_gap"])>=.015
        old=db.execute("SELECT file_id,record_json FROM pokopia_portrait_reference WHERE portrait_id=?",(pid,)).fetchone()
        assert old and old[0] is None
        src=db.execute("SELECT source_path FROM asset_file WHERE id=?",(fid,)).fetchone()[0]
        grade="M37_TYPED_ASSET_VISUAL_CANDIDATE_NOT_GAME_ID"
        db.execute("UPDATE pokopia_portrait_reference SET candidate_status=?,source_oid=NULL,source_path=?,file_id=?,record_json=? WHERE portrait_id=?",
            (grade,src,fid,compact({"previous":json.loads(old[1]),"recovered":x}),pid))
        db.execute("INSERT INTO pokopia_reference VALUES (?,?,?,?,?)",("villager",str(pid),fid,grade,compact(x)))
        db.execute("INSERT INTO pokopia_recovered_portrait VALUES (?,?,?,?,?,?)",(pid,fids[h],fid,float(x["mae"]),float(x["best_gap"]),compact(x)))
    for name,h in EVIDENCE.items():db.execute("INSERT INTO pokopia_evidence VALUES (?,?)",("M36-M37/"+name,h))
    assert db.execute("SELECT count(*) FROM pokopia_portrait_reference WHERE file_id IS NOT NULL").fetchone()[0]==369
    return {"published":True,"paths":554,"decoded_pngs":492,"new_distinct_content":487,"mounted_icons":124,"recovered_portraits":62,"runtime_game_ids_verified":0,"revision":REV}
