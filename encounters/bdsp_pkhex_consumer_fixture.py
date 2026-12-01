"""Export a temporary PKHeX consumer fixture from the real Hub schema8 DB."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path
from bdsp_full_database_adapter import replay
from bdsp_release_gate import gate, TARGETS

def export(db, out):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or db.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("database integrity failure")
    rows=db.execute("SELECT id,path,edition,git_blob,bytes,sha256 FROM source WHERE game='BDSP' AND layer='native_generated'").fetchall()
    if len(rows)!=4 or {r[1] for r in rows}!=set(TARGETS):
        raise ValueError("generated source coverage mismatch")
    outputs={}
    expected={}
    for sid,name,edition,blob,size,sha in rows:
        if edition!=name.split("_")[1].split(".")[0]:
            raise ValueError("edition mismatch")
        inputs=db.execute("""SELECT s.path,s.layer,s.game,s.repository FROM bdsp_generation_input g
            JOIN source s ON s.id=g.input_source_id WHERE g.output_source_id=?""",(sid,)).fetchall()
        tails=[p.rsplit("/",1)[-1] for p,_,_,_ in inputs]
        if sorted(tails)!=(["ugdata"] if "_underground" in name else ["gamesettings","masterdatas"]):
            raise ValueError("incorrect native input association: "+name)
        if any((l,g,r)!=("native","BDSP","969981/BDSP_Resources") for _,l,g,r in inputs):
            raise ValueError("invalid native input identity")
        scope,proof=db.execute("SELECT proof_scope,proof_json FROM generation_evidence WHERE source_id=?",(sid,)).fetchone()
        p=json.loads(proof)
        if scope!="fresh_native_reference_calibrated_byte_identity" or p["runtime_verified"] or p["reference_payload_read"] or not p["policy_reference_calibrated"]:
            raise ValueError("incorrect proof scope")
        raw=replay(db,sid)
        actual=(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest(),len(raw),hashlib.sha256(raw).hexdigest())
        if actual!=(blob,size,sha):
            raise ValueError("source hash mismatch")
        outputs[name]=raw
        areas=[]
        for ai,z,t in db.execute("SELECT area_index,zone_id,slot_type FROM bdsp_generated_area WHERE source_id=? ORDER BY area_index",(sid,)):
            if ai!=len(areas):
                raise ValueError("area ordinal gap")
            slots=[]
            for si,s,f,lo,hi in db.execute("SELECT slot_index,species_national,form_raw,level_min,level_max FROM pkl_record WHERE source_id=? AND area_index=? ORDER BY slot_index",(sid,ai)):
                if si!=len(slots):
                    raise ValueError("slot ordinal gap")
                slots.append([s,f,lo,hi])
            areas.append(dict(location=z,type=t,slots=slots))
        expected[name]=areas
    gate(outputs)
    if db.execute("SELECT count(*) FROM bdsp_generation_input").fetchone()[0]!=6:
        raise ValueError("source link coverage mismatch")
    if db.execute("SELECT count(*) FROM reference_encounter_index r JOIN source s ON s.id=r.source_id WHERE s.layer!='reference'").fetchone()[0]:
        raise ValueError("reference contamination")
    if sum(len(a) for a in expected.values())!=1644 or sum(len(a["slots"]) for v in expected.values() for a in v)!=57922:
        raise ValueError("fixture coverage mismatch")
    out.mkdir(parents=True,exist_ok=False)
    for name,raw in outputs.items():
        (out/name).write_bytes(raw)
    (out/"expected.json").write_text(json.dumps(expected,separators=(",",":")),encoding="utf-8")
    print("PASS four generated sources, six native input edges, 1644 areas, 57922 slots; runtime proof not asserted")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parent.parent
    out=a.output.resolve()
    if root in (out,*out.parents):
        raise ValueError("fixture output must be outside Hub")
    with sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True) as db:
        export(db,out)
