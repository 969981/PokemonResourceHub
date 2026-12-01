"""Build local SQLite/JSON/CSV from pinned native and reference encounter inputs."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sqlite3
import shutil
import tempfile
import urllib.request

from lgpe_native import HERE,native,digest,DECODERS
from lgpe_zone_crosswalk import join
from lgpe_location_audit import parse_debug,candidates,TEXT_BLOB
from verify_reference_pkl import FILES,PIN
import lgpe_pkl
import bdsp_pkl

TABLES=("source","area","encounter_group","slot","event","catalog_record","za_spawner","za_transform","za_target","za_dimension_ref","pkl_record","generation_evidence","bdsp_ug_asset","bdsp_ug_row","bdsp_native_object","bdsp_native_sheet_row","bdsp_field_slot","bdsp_generated_area","bdsp_generation_input")
MEDIA=("Ground","Water","OldRod","GoodRod","SuperRod","Sky")
TEXT_PATH="PKHeX.Core/Resources/text/locations/gen7/text_gg_00000_en.txt"

def j(value):
    # Preserve all large integer values as decimal strings inside JSON payloads.
    def safe(x):
        if type(x) is int and abs(x)>9007199254740991:
            return str(x)
        if isinstance(x,dict):
            return {k:safe(v) for k,v in x.items()}
        if isinstance(x,list):
            return [safe(v) for v in x]
        return x
    return json.dumps(safe(value),ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)

def connect(path):
    db=sqlite3.connect(path)
    db.row_factory=sqlite3.Row
    db.executescript((HERE/"database/schema.sql").read_text(encoding="utf-8"))
    return db

def insert(db,table,**row):
    if table not in TABLES:
        raise ValueError("unknown table")
    cols=",".join(row)
    return db.execute(f"INSERT INTO {table} ({cols}) VALUES ({','.join('?' for _ in row)})",tuple(row.values())).lastrowid

def source(db,meta,raw,layer,edition):
    if digest(raw)!=meta["git_blob"] or ("bytes" in meta and len(raw)!=meta["bytes"]):
        raise ValueError("source mismatch: "+meta["path"])
    return insert(db,"source",game=meta["game"],edition=edition,layer=layer,
                  repository=meta["repository"],revision=meta["commit"],path=meta["path"],
                  git_blob=meta["git_blob"],bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())

def add_reference(db,src,doc,game,method):
    for i,a in enumerate(doc["areas"]):
        aid=insert(db,"area",source_id=src,source_index=i,reference_location=a["location"],
                   mapping_status="reference_location_only",raw_json=j({k:v for k,v in a.items() if k!="slots"}))
        gid=insert(db,"encounter_group",area_id=aid,method=method,reference_slot_type=a.get("slot_type"),
                   reference_reserved=a["reserved"],crossover_to1=a.get("to_area1"),crossover_to2=a.get("to_area2"))
        for si,s in enumerate(a["slots"]):
            insert(db,"slot",group_id=gid,source_index=si,reference_species=s["species"],
                   reference_form=0 if game=="LGPE" else s["form"],level_min=s["level_min"],level_max=s["level_max"],
                   crossover_flags=s.get("crossover_flags"),reserved_bit10=s.get("reserved_bit10"),
                   evidence_status="reference_decoded")

def add_native_wild(db,src,doc,mapping,evidence):
    for i,(t,m) in enumerate(zip(doc["tables"],mapping,strict=True)):
        if int(m["zone_id_hex"],16)!=t["ZoneID"]:
            raise ValueError("mapping identity mismatch")
        aid=insert(db,"area",source_id=src,source_index=i,native_zone_hex=m["zone_id_hex"],
                   native_zone_label=m["zone_label"],native_area=m["area"],native_description=m["description"],
                   location_candidate=m["pkhex_location_candidate"],mapping_status="name_candidate_not_runtime_verified",
                   zone_evidence_id=evidence[0],debug_evidence_id=evidence[1],text_evidence_id=evidence[2],
                   raw_json=j({k:v for k,v in t.items() if not isinstance(v,list)}))
        for medium in MEDIA:
            gid=insert(db,"encounter_group",area_id=aid,method=medium,native_spawn_allowed=t.get(medium+"SpawnAllowed"),
                       native_spawn_count_max=t.get(medium+"SpawnCountMax"),native_spawn_duration=t.get(medium+"SpawnDuration"),
                       native_encounter_rate=t[medium+"TableEncounterRate"],native_level_min=t[medium+"TableLevelMin"],
                       native_level_max=t[medium+"TableLevelMax"],native_probability_total=t[medium+"TableRandChanceTotal"])
            for si,s in enumerate(t[medium+"Table"]):
                insert(db,"slot",group_id=gid,source_index=si,native_species=s["Species"],native_form=s["Form"],
                       level_min=t[medium+"TableLevelMin"],level_max=t[medium+"TableLevelMax"],probability=s["Probability"],
                       evidence_status="native_decoded_not_runtime_verified")

def add_events(db,src,doc,kind):
    for r in doc["entries"]:
        p=r["properties"]
        h=p["HashTradeID"] if kind=="trade" else p["Hash"]
        insert(db,"event",source_id=src,source_index=r["index"],kind=kind,native_species=p["Species"],
               native_form=p["Form"],level=p["Level"],event_hash_hex=f"{h:016x}",properties_json=j(p),
               raw_hex=r["raw_hex"],evidence_status="native_decoded_not_runtime_verified")

def safe_read(root,relative):
    p=(root/relative).resolve()
    if root not in p.parents:
        raise ValueError("input escapes root")
    return p.read_bytes()

def pkmeta(game,path,blob,size=None):
    d=dict(game=game,repository="kwsch/PKHeX",commit=PIN,path=path,git_blob=blob)
    if size is not None:
        d["bytes"]=size
    return d

def read_public(path,size):
    with urllib.request.urlopen(f"https://raw.githubusercontent.com/kwsch/PKHeX/{PIN}/{path}",timeout=45) as r:
        return r.read(size+1)

def populate(db,lgpe,pkhex,public):
    def reference(path,size):
        return read_public(path,size) if public else safe_read(pkhex,path)
    for gen,name,blob,size in FILES:
        game="LGPE" if gen=="Gen7" else "BDSP"
        path=f"PKHeX.Core/Resources/legality/wild/{gen}/encounter_{name}.pkl"
        raw=reference(path,size)
        sid=source(db,pkmeta(game,path,blob,size),raw,"reference",name.split("_")[0])
        codec=lgpe_pkl if game=="LGPE" else bdsp_pkl
        doc=codec.decode(raw)
        if codec.encode(doc)!=raw:
            raise ValueError("reference byte replay failed")
        add_reference(db,sid,doc,game,"underground" if "_underground" in name else "wild_reference")
    if lgpe is None:
        return
    manifest=json.loads((HERE/"manifest.json").read_text(encoding="utf-8"))
    def load(name,layer,edition):
        meta,=[r for r in manifest["payload_index"] if r["game"]=="LGPE" and r["kind"].startswith("native") and Path(r["path"]).name==name]
        raw=safe_read(lgpe,meta["path"])
        return source(db,meta,raw,layer,edition),raw
    zid,z=load("ZoneNameHashTable.tbl","mapping_evidence","shared")
    did,d=load("area_zone_name_table.bin","mapping_evidence","shared")
    txt=reference(TEXT_PATH,626)
    tid=source(db,pkmeta("LGPE",TEXT_PATH,TEXT_BLOB,626),txt,"mapping_evidence","shared")
    labels=native.tbl_labels(z)
    _,debug=parse_debug(d)
    locations=txt.decode("utf-8-sig").splitlines()
    for e in ("p","e"):
        name=f"encount_data_{e}.bin"
        sid,raw=load(name,"native","g"+e)
        doc=DECODERS[name](raw)
        add_native_wild(db,sid,doc,candidates(join(labels,doc),debug,locations),(zid,did,tid))
    for name,kind in (("event_encount.bin","static"),("add_poke.bin","gift"),("field_trade_data.bin","trade")):
        sid,raw=load(name,"native","shared")
        add_events(db,sid,DECODERS[name](raw),kind)

def csv_cell(v):
    if v is None:
        return r"\N"
    if isinstance(v,str) and v.startswith("\\"):
        return "\\"+v
    return str(v)

def export_and_verify(db,out):
    if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("SQLite integrity failure")
    counts={}
    for table in TABLES:
        cur=db.execute(f"SELECT * FROM {table} ORDER BY id")
        names=[c[0] for c in cur.description]
        rows=[dict(r) for r in cur]
        jp=out/(table+".json")
        cp=out/(table+".csv")
        jp.write_text(json.dumps(rows,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        with cp.open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.writer(f);w.writerow(names)
            w.writerows([csv_cell(r[n]) for n in names] for r in rows)
        if json.loads(jp.read_text(encoding="utf-8"))!=rows:
            raise ValueError("JSON export mismatch: "+table)
        with cp.open(encoding="utf-8-sig",newline="") as f:
            reader=csv.reader(f)
            if next(reader)!=names:
                raise ValueError("CSV header mismatch")
            for row,expected in zip(reader,rows,strict=True):
                if row!=[csv_cell(expected[n]) for n in names]:
                    raise ValueError("CSV export mismatch: "+table)
        counts[table]=len(rows)
    return counts

def run(output,lgpe=None,pkhex=None,public=False,za=None,swsh=None,extended=False,sv_native=None,sv_sources=None,sv_collisions=None,pla_native=None,pla_source=None,bdsp_source=None,bdsp_full=False):
    output=Path(output).resolve()
    bdsp_source=Path(bdsp_source).resolve() if bdsp_source is not None else None
    if bdsp_full and bdsp_source is None:
        raise ValueError('--bdsp-full requires --bdsp-source')
    lgpe=Path(lgpe).resolve() if lgpe is not None else None
    pkhex=Path(pkhex).resolve() if pkhex is not None else None
    za=Path(za).resolve() if za is not None else None
    swsh=Path(swsh).resolve() if swsh is not None else None
    sv_native,sv_sources,sv_collisions,pla_native,pla_source=(Path(p).resolve() if p is not None else None for p in (sv_native,sv_sources,sv_collisions,pla_native,pla_source))
    if sum(p is not None for p in (sv_native,sv_sources,sv_collisions)) not in (0,3) or (pla_native is None)!=(pla_source is None):
        raise ValueError("incomplete native generation inputs")
    if public == (pkhex is not None):
        raise ValueError("choose exactly one reference input")
    if output.exists() or any(r in (output,*output.parents) for r in (HERE.parent,lgpe,pkhex,za,swsh,sv_native,pla_native,pla_source,bdsp_source) if r is not None):
        raise ValueError("output must be new and outside Hub/input")
    output.parent.mkdir(parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(prefix=".encounter-",dir=output.parent))
    try:
        db=connect(tmp/"encounters.sqlite")
        try:
            with db:
                populate(db,lgpe,pkhex,public)
                from modern_catalog_adapter import add_za,add_swsh
                manifest=json.loads((HERE/"manifest.json").read_text(encoding="utf-8"))
                if bdsp_source is not None:
                    from bdsp_database_adapter import add_bdsp
                    add_bdsp(db,bdsp_source,manifest,source,insert,j,safe_read)
                    if bdsp_full:
                        from bdsp_full_database_adapter import add_full
                        add_full(db,bdsp_source,manifest,source,insert,j,safe_read)
                if za is not None:
                    add_za(db,za,manifest,source,insert,j,safe_read)
                    from za_relationship_adapter import add_relationships
                    add_relationships(db,za,manifest,source,insert,j,safe_read)
                if swsh is not None:
                    add_swsh(db,swsh,manifest,source,insert,j,safe_read)
                from generated_pkl_adapter import add_references,add_sv,add_pla,generated
                if swsh is not None:
                    from swsh_database_adapter import add_max_lair
                    add_max_lair(db,swsh,manifest,source,insert,j,safe_read,generated)
                if extended:
                    add_references(db,pkhex,public,source,insert,j,safe_read)
                    from early_pkl_adapter import add_early
                    from generated_pkl_adapter import add_records
                    add_early(db,pkhex,public,source,insert,j,safe_read,add_records)
                    from early_special_adapter import add_special
                    add_special(db,pkhex,public,source,insert,j,safe_read,add_records)
                if sv_native is not None:
                    add_sv(db,sv_native,sv_sources,sv_collisions,source,insert,j)
                if pla_native is not None:
                    add_pla(db,pla_native,pla_source,manifest,source,insert,j,safe_read)
            counts=export_and_verify(db,tmp)
            if counts["slot"]<59298:
                raise ValueError("incomplete reference import")
            refcounts=[db.execute("SELECT count(*) FROM "+t+" "+clause).fetchone()[0] for t,clause in (("area","WHERE reference_location IS NOT NULL"),("slot","WHERE reference_species IS NOT NULL"))]
            if refcounts!=[1714,59298]:
                raise ValueError("reference counts mismatch")
            ext_count=db.execute("SELECT count(*) FROM pkl_record p JOIN source s ON s.id=p.source_id WHERE s.layer='reference'").fetchone()[0]
            if ext_count!=(134293 if extended else 0):
                raise ValueError("extended reference count mismatch")
            receipt={"schema":8,"bdsp_full_loaded":bdsp_full,"bdsp_native_loaded":bdsp_source is not None,"extended_reference_rows":ext_count,"reference_total":refcounts[1]+ext_count,"extended_reference":extended,"sv_generated_loaded":sv_native is not None,"pla_generated_loaded":pla_native is not None,"za_loaded":za is not None,"swsh_derived_loaded":swsh is not None,"counts":counts,"reference_areas":refcounts[0],"reference_slots":refcounts[1],"native_loaded":lgpe is not None,"sqlite_integrity":"ok","json_csv_parity":"ok","runtime_legality_verified":False}
            bdsp_counts = dict(db.execute("SELECT a.kind,count(*) FROM bdsp_ug_row r JOIN bdsp_ug_asset a ON a.id=r.asset_id GROUP BY a.kind"))
            expected_bdsp={"region":491,"position":75,"special":77,"randmark":20,"pokemon":493,"level":9} if bdsp_source is not None else {}
            if bdsp_counts!=expected_bdsp:
                raise ValueError("BDSP native count mismatch")
            receipt["bdsp_native_counts"]=bdsp_counts
            receipt["bdsp_generated_slots"]=db.execute("SELECT count(*) FROM bdsp_generated_encounter").fetchone()[0]
            if receipt["bdsp_generated_slots"]!=(57922 if bdsp_full else 0):
                raise ValueError("BDSP generated count mismatch")
            if db.execute("SELECT count(*) FROM reference_encounter_index").fetchone()[0]!=receipt["reference_total"]:
                raise ValueError("reference index count mismatch")
            special_counts = dict(db.execute("SELECT p.kind,count(*) FROM pkl_record p JOIN source s ON s.id=p.source_id WHERE s.layer='reference' AND p.kind IN ('pcny_gift','pokewalker') GROUP BY p.kind"))
            if special_counts != ({"pcny_gift":50,"pokewalker":162} if extended else {}):
                raise ValueError("early special reference count mismatch")
            receipt["early_special_reference_counts"] = special_counts
            receipt["reference_nonzero_species_rows"]=db.execute("SELECT count(*) FROM reference_species_index").fetchone()[0]
            receipt["reference_species_zero_rows"]=receipt["reference_total"]-receipt["reference_nonzero_species_rows"]
            if extended and db.execute("SELECT count(*) FROM pkl_record p JOIN source s ON s.id=p.source_id WHERE s.game IN ('Gen1','Gen2','Gen3','Gen4','Gen5','Gen6','Gen7') AND s.layer='reference' AND p.species_national=0").fetchone()[0]!=16667:
                raise ValueError("early placeholder count mismatch")
            if za is not None and extended:
                from za_reference_coverage import from_db
                coverage=from_db(db)
                (tmp/"za_reference_coverage.json").write_text(json.dumps(coverage,indent=2)+"\n",encoding="utf-8")
                receipt["za_species_form_coverage"]={k:v for k,v in coverage.items() if k not in ("derived_only","reference_only")}
        finally:
            db.close()
        (tmp/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
        if output.exists():
            raise FileExistsError(output)
        tmp.rename(output)
        return receipt
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--lgpe-source",type=Path)
    p.add_argument("--bdsp-source",type=Path)
    p.add_argument("--bdsp-full",action="store_true",help="require all three native BDSP containers and regenerate four PKLs")
    p.add_argument("--za-source",type=Path)
    p.add_argument("--swsh-source",type=Path)
    p.add_argument("--extended-reference",action="store_true")
    p.add_argument("--sv-native-output",type=Path)
    p.add_argument("--sv-source-manifest",type=Path)
    p.add_argument("--sv-collision-manifest",type=Path)
    p.add_argument("--pla-native-output",type=Path)
    p.add_argument("--pla-source",type=Path)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--pkhex",type=Path)
    g.add_argument("--public-reference",action="store_true")
    a=p.parse_args()
    print(json.dumps(run(a.output,a.lgpe_source,a.pkhex,a.public_reference,a.za_source,a.swsh_source,a.extended_reference,a.sv_native_output,a.sv_source_manifest,a.sv_collision_manifest,a.pla_native_output,a.pla_source,a.bdsp_source,a.bdsp_full),sort_keys=True))
