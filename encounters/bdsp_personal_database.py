"""Independent BDSP personal SQLite resource; original decoded data, not a runtime object.

Preserve explicit IDs and raw serialized fields. Candidate form resolution
is separate from direct row queries and never labelled native-runtime proof.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3

# Exact order and scalar widths from accepted native TypeTree artifact
# 15563278559. Object offsets below are natural-alignment candidates, not
# an assumption that serialized and managed bytes have the same layout.
FIELDS=(
("valid_flag",1),("id",2),("monsno",2),("form_index",2),("form_max",1),
("color",1),("gra_no",2),("basic_hp",1),("basic_atk",1),("basic_def",1),
("basic_agi",1),("basic_spatk",1),("basic_spdef",1),("type1",1),("type2",1),
("get_rate",1),("rank",1),("exp_value",2),("item1",2),("item2",2),("item3",2),
("sex",1),("egg_birth",1),("initial_friendship",1),("egg_group1",1),
("egg_group2",1),("grow",1),("tokusei1",2),("tokusei2",2),("tokusei3",2),
("give_exp",2),("height",2),("weight",2),("chihou_zukan_no",2),
("machine1",4),("machine2",4),("machine3",4),("machine4",4),("hiden_machine",4),
("egg_monsno",2),("egg_formno",2),("egg_formno_kawarazunoishi",2),
("egg_form_inherit_kawarazunoishi",1))
ADD=(("valid_flag",1),("monsno",2),("formno",2),("isEnableSynchronize",1),("escape",1),("isDisableReverce",1))
SOURCE_BLOB="edd98fb2f0d84d2b76de0ab0fbdf7da809708871"
def layout_candidates():
    offset=16;result=[]
    for name,width in FIELDS:
        offset=(offset+width-1)//width*width
        result.append(dict(field=name,width=width,offset_candidate=offset))
        offset+=width
    return result

def ev_yield(value):
    if not 0<=value<=65535:raise ValueError("invalid packed EV field")
    return {k:(value>>(2*i))&3 for i,k in enumerate(("hp","atk","def","spe","spa","spd"))}

def validate_rows(rows,fields,count):
    if len(rows)!=count:raise ValueError("original row count")
    for row in rows:
        if set(row)!=set(k for k,_ in fields):raise ValueError("serialized field set drift")
        for k,width in fields:
            if type(row[k]) is not int or not 0<=row[k]<(1<<(8*width)):
                raise ValueError("invalid unsigned field: "+k)

def create_table(db,name,fields,rows):
    names=[k for k,_ in fields]
    columns=",".join('"'+k+'" INTEGER NOT NULL' for k in names)
    db.execute(f"CREATE TABLE {name}(ordinal INTEGER PRIMARY KEY,{columns})")
    db.executemany(f"INSERT INTO {name} VALUES("+",".join("?" for _ in range(len(names)+1))+")",
        [(i,*[row[k] for k in names]) for i,row in enumerate(rows)])

def form_candidates(rows):
    out=[]
    for species in range(1,494):
        base=rows[species]
        if base["monsno"]!=species:continue
        for form in range(max(1,base["form_max"])):
            target=species
            if form and base["valid_flag"] and base["form_index"] and form<base["form_max"]:
                target=base["form_index"]+form-1
            if 0<=target<len(rows) and rows[target]["monsno"]==species:
                out.append((species,form,target,"static_candidate"))
    return out

def build(db,rows,additional,source):
    validate_rows(rows,FIELDS,560);validate_rows(additional,ADD,651)
    if source.get("git_blob")!=SOURCE_BLOB:raise ValueError("original source identity")
    with db:
        create_table(db,"personal",FIELDS,rows)
        create_table(db,"additional",ADD,additional)
        db.execute("CREATE INDEX personal_species ON personal(monsno)")
        db.execute("CREATE INDEX personal_id ON personal(id)")
        db.execute("CREATE INDEX additional_species_form ON additional(monsno,formno)")
        db.execute("CREATE TABLE form_candidate(species INTEGER,form INTEGER,ordinal INTEGER REFERENCES personal(ordinal),evidence TEXT NOT NULL,PRIMARY KEY(species,form))")
        candidates=form_candidates(rows)
        db.executemany("INSERT INTO form_candidate VALUES(?,?,?,?)",candidates)
        db.execute("CREATE TABLE provenance(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
        meta=dict(source=source,schema_version=1,scope="decoded_serialized_data",
            native_runtime_lookup_verified=False,parameter_dispatch_verified=False,
            layout_candidates=layout_candidates())
        db.executemany("INSERT INTO provenance VALUES(?,?)",[(k,json.dumps(v,sort_keys=True)) for k,v in meta.items()])
    return dict(personal_rows=len(rows),additional_rows=len(additional),field_count=len(FIELDS),
        form_candidates=len(candidates),native_runtime_lookup_verified=False)

def verify_roundtrip(db,table,fields,expected):
    """Compare every original value and ordinal, not merely row counts."""
    names=[k for k,_ in fields]
    columns=",".join('"'+k+'"' for k in names)
    actual=list(db.execute(f"SELECT ordinal,{columns} FROM {table} ORDER BY ordinal"))
    if len(actual)!=len(expected):raise ValueError("roundtrip row count: "+table)
    for ordinal,(row,src) in enumerate(zip(actual,expected)):
        if tuple(row)!=(ordinal,*[src[k] for k in names]):
            raise ValueError(f"roundtrip data mismatch: {table} ordinal {ordinal}")
    return len(expected)*len(names)

class PersonalDataCore:
    def __init__(self,db):
        self.db=db;db.row_factory=sqlite3.Row
    def by_species(self,species):
        return [dict(r) for r in self.db.execute("SELECT * FROM personal WHERE monsno=? ORDER BY ordinal",(species,))]
    def by_id(self,data_id):
        rows=list(self.db.execute("SELECT * FROM personal WHERE id=?",(data_id,)))
        if len(rows)!=1:raise LookupError("missing or ambiguous explicit ID")
        return dict(rows[0])
    def get_candidate(self,species,form):
        row=self.db.execute("SELECT p.*,f.evidence FROM form_candidate f JOIN personal p ON p.ordinal=f.ordinal WHERE f.species=? AND f.form=?",(species,form)).fetchone()
        if row is None:raise LookupError("unresolved species/form")
        return dict(row)
    def get_param(self,species,form,param):
        from bdsp_personal_param_reference import get_param
        return get_param(self.get_candidate(species,form),param)
    def additional(self,species,form):
        return [dict(r) for r in self.db.execute("SELECT * FROM additional WHERE monsno=? AND formno=? ORDER BY ordinal",(species,form))]

def main():
    from bdsp_personal_accessor_audit import read_rows,SOURCE
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path);p.add_argument("--db",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.db.exists() or a.output.exists():raise ValueError("output exists")
    tables=read_rows(a.source.resolve() if a.source else None)
    rows,identity=tables["PersonalTable"];extra,extra_identity=tables["AddPersonalTable"]
    with sqlite3.connect(a.db) as db:
        db.execute("PRAGMA foreign_keys=ON")
        report=build(db,rows,extra,SOURCE|dict(personal_object=identity,additional_object=extra_identity))
    with sqlite3.connect(f"file:{a.db.resolve()}?mode=ro",uri=True) as db:
        core=PersonalDataCore(db)
        report["integrity"]=db.execute("PRAGMA integrity_check").fetchone()[0]
        report["foreign_key_errors"]=len(db.execute("PRAGMA foreign_key_check").fetchall())
        for species,sex,friendship in ((481,255,140),(488,254,100)):
            row=core.get_candidate(species,0)
            if (row["monsno"],row["sex"],row["initial_friendship"],row["tokusei1"],row["tokusei2"],row["tokusei3"])!=(species,sex,friendship,26,26,26):
                raise ValueError("roaming source readback mismatch")
        report["target_readback"]=2
        report["personal_field_readback"]=verify_roundtrip(db,"personal",FIELDS,rows)
        report["additional_field_readback"]=verify_roundtrip(db,"additional",ADD,extra)
        report["personal_readback_count"]=db.execute("SELECT COUNT(*) FROM personal").fetchone()[0]
        report["additional_readback_count"]=db.execute("SELECT COUNT(*) FROM additional").fetchone()[0]
    if report["integrity"]!="ok" or report["foreign_key_errors"] or report["personal_readback_count"]!=560 or report["additional_readback_count"]!=651:
        raise ValueError("SQLite readback failure")
    report["database_sha256"]=hashlib.sha256(a.db.read_bytes()).hexdigest()
    with a.output.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":main()
