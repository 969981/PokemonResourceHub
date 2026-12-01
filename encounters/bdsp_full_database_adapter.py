"""Schema8: fresh BDSP generation from original containers, separated from reference index."""
import hashlib
from bdsp_masterdata_inventory import read_input,inspect
from bdsp_gamesettings_native import extract
from bdsp_field_database import MONS_FIELDS,RATE_FIELDS,SHEET_COUNTS
import bdsp_field_fixed_policy as field
import bdsp_minimap_policy as ug
from bdsp_release_gate import gate
import bdsp_pkl

def native_object(db,sid,name,target,edition,sheets,insert,j):
    obj=target["object"]
    oid=insert(db,"bdsp_native_object",source_id=sid,name=name,path_id=str(target["path_id"]),
        edition=edition,object_offset=obj["offset"],object_bytes=obj["size"],
        metadata_json=j({k:v for k,v in target.items() if k not in ("data","sheets","Map","Icon","MapGroup")}))
    for sheet,rows in sheets.items():
        for i,row in enumerate(rows):
            zone=next((row[k] for k in ("zoneID","ZoneID","zoneid") if k in row and isinstance(row[k],int)),None)
            rid=insert(db,"bdsp_native_sheet_row",object_id=oid,sheet=sheet,source_index=i,zone_raw=zone,properties_json=j(row))
            if name.startswith("FieldEncountTable_") and sheet=="table":
                for f in MONS_FIELDS:
                    for n,s in enumerate(row[f]):
                        insert(db,"bdsp_field_slot",region_row_id=rid,field=f,slot_index=n,
                               species_raw=s["monsNo"],level_min=s["minlv"],level_max=s["maxlv"],rate_raw=row.get(RATE_FIELDS.get(f,"")))
    return oid

def replay(db,sid):
    areas=[]
    import json
    for ai,z,t,r in db.execute("SELECT area_index,zone_id,slot_type,reserved FROM bdsp_generated_area WHERE source_id=? ORDER BY area_index",(sid,)):
        slots=[]
        for s,f,lo,hi,p in db.execute("SELECT species_national,form_raw,level_min,level_max,properties_json FROM pkl_record WHERE source_id=? AND area_index=? ORDER BY slot_index",(sid,ai)):
            slots.append(dict(species=s,form=f,level_min=lo,level_max=hi,reserved_bit10=json.loads(p)["reserved_bit10"]))
        areas.append(dict(location=z,slot_type=t,reserved=r,slots=slots))
    return bdsp_pkl.encode(dict(schema=bdsp_pkl.SCHEMA,areas=areas))

def import_generated(db,name,raw,receipt,inputs,source,insert,j):
    edition=name.split("_")[1].split(".")[0]
    kind="underground" if "_underground" in name else "wild_generated"
    identity=hashlib.sha256(j(receipt).encode()).hexdigest()
    meta=dict(game="BDSP",repository="local/BDSP",commit=identity,path=name,
              git_blob=receipt["git_blob"],bytes=receipt["bytes"])
    sid=source(db,meta,raw,"native_generated",edition)
    insert(db,"generation_evidence",source_id=sid,proof_scope="fresh_native_reference_calibrated_byte_identity",
           proof_json=j(dict(receipt=receipt,policy_reference_calibrated=True,runtime_verified=False,reference_payload_read=False)))
    for input_id in inputs:
        insert(db,"bdsp_generation_input",output_source_id=sid,input_source_id=input_id)
    idx=0
    for ai,a in enumerate(bdsp_pkl.decode(raw)["areas"]):
        insert(db,"bdsp_generated_area",source_id=sid,area_index=ai,zone_id=a["location"],slot_type=a["slot_type"],reserved=a["reserved"])
        for si,s in enumerate(a["slots"]):
            insert(db,"pkl_record",source_id=sid,kind=kind,area_index=ai,slot_index=si,record_index=idx,
                   species_national=s["species"],form_raw=s["form"],level_min=s["level_min"],level_max=s["level_max"],
                   properties_json=j(dict(reserved_bit10=s["reserved_bit10"])))
            idx+=1
    if replay(db,sid)!=raw:
        raise ValueError("Hub generated PKL replay mismatch: "+name)
    return sid

def add_full(db,root,manifest,source,insert,j,safe_read):
    meta,=[r for r in manifest["payload_index"] if r["game"]=="BDSP" and r["path"].endswith("/UnderGround/data/ugdata")]
    uraw=safe_read(root,meta["path"])
    uid,=db.execute("SELECT id FROM source WHERE game='BDSP' AND layer='native' AND path=?",(meta["path"],)).fetchone()
    graw,gmeta=read_input("gamesettings",root)
    mraw,mmeta=read_input("masterdatas",root)
    gid=source(db,dict(game="BDSP",**gmeta),graw,"native","shared")
    mid=source(db,dict(game="BDSP",**mmeta),mraw,"native","shared")
    targets=extract(graw)["targets"]
    typed=inspect(mraw,"masterdatas")["typed"]
    for name,t in targets.items():
        if t["status"]!="fully_decoded":
            raise ValueError("native object decode failed: "+name)
        d=t["data"]
        sheets={k:v for k,v in d.items() if isinstance(v,list)}
        # Non-array values and exact object metadata, including GameSettings pointers.
        t=dict(t,scalar_fields={k:v for k,v in d.items() if k not in sheets})
        native_object(db,gid,name,t,{"FieldEncountTable_d":"bd","FieldEncountTable_p":"sp"}.get(name,"shared"),sheets,insert,j)
    for name,t in typed.items():
        native_object(db,mid,name,t,"shared",t["sheets"],insert,j)
    mini=ug.read_mini(uraw)
    native_object(db,uid,"UgMiniMap",mini,"shared",{k:mini[k] for k in ("Map","Icon","MapGroup")},insert,j)
    _,uoutputs=ug.generate(uraw)
    outputs={f"encounter_{e}_underground.pkl":raw for e,raw in uoutputs.items()}
    for e,name in (("bd","FieldEncountTable_d"),("sp","FieldEncountTable_p")):
        doc,conflicts=field.generate(targets[name]["data"],typed["HoneyTree"]["sheets"])
        if conflicts:
            raise ValueError("conflicting field regions")
        outputs[f"encounter_{e}.pkl"]=bdsp_pkl.encode(doc)
    receipts=gate(outputs)
    for name,raw in outputs.items():
        import_generated(db,name,raw,receipts[name],(uid,) if "_underground" in name else (gid,mid),source,insert,j)
    expected={"bdsp_native_object":83,"bdsp_field_slot":19032,"bdsp_generated_area":1644,
              "bdsp_generation_input":6,"bdsp_generated_encounter":57922}
    for table,n in expected.items():
        if db.execute("SELECT count(*) FROM "+table).fetchone()[0]!=n:
            raise ValueError("BDSP full count mismatch: "+table)
    if db.execute("SELECT count(*) FROM reference_encounter_index r JOIN source s ON s.id=r.source_id WHERE s.layer!='reference'").fetchone()[0]:
        raise ValueError("generated data leaked into reference index")
