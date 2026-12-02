"""BDSP roaming species composition using original serialized PersonalTable rows.

This is segmented original execution with explicit data-lookup boundaries,
not an end-to-end IL2CPP or roaming save verification.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from bdsp_personal_native_inventory import PIN,REPO,PML
from bdsp_native_rng_replay import OBJ,BOUNDED,execute,checked_windows
from bdsp_native_seeded_rng import NativeSeededRng
from bdsp_native_identity_replay import FIX,RAW,START,MASK32,MASK64,audit_helpers as identity_helpers
from bdsp_native_pid_replay import PID_RANDOM,initialized_metadata
from bdsp_native_generator_core import generate_prefix
from bdsp_native_iv_replay import ARRAY,WRAPPER,INNER
from bdsp_native_ability_replay import END as PREFIX_END
from bdsp_native_generator_tail import PersonalTraits,generate_tail,resolve_personal_traits,END as TAIL_END
from bdsp_native_traits_replay import NATURE_START,audit_helpers
from bdsp_native_size_gender_replay import TABLE,size_dispatch,SEX_START

SOURCE_BLOB="edd98fb2f0d84d2b76de0ab0fbdf7da809708871"
GETTERS={38407328:"GetPersonalData",38407760:"GetDataID",38408176:"GetParam"}
TARGETS=(481,488)

def load_personal(report):
    if report["repository"]!=REPO or report["commit"]!=PIN:raise ValueError("source revision")
    candidates=[r for r in report["reports"] if r["source"]["git_blob"]==SOURCE_BLOB
        and r["source"]["path"]==PML+"/personal_masterdatas" and r["source"]["bytes"]==125957]
    source,=candidates
    objects=[o for n in source["nodes"] for o in n["monobehaviours"]
        if o["name"]=="PersonalTable" and o["status"]=="fully_consumed"]
    obj,=objects
    array,=[a for a in obj["arrays"] if a["path"]==["Personal"] and a["count"]==560
        and "monsno" in a["explicit_species_keys"]]
    result={}
    for species in TARGETS:
        row,=[r for r in array["target_rows"] if r["values"]["monsno"]==species]
        v=row["values"]
        if v["form_index"]!=0 or v["form_max"]!=1:raise ValueError("single-form target changed")
        traits=PersonalTraits(v["form_max"],v["sex"],v["initial_friendship"],
            tuple(v["tokusei"+str(i)] for i in (1,2,3)))
        result[species]=(traits,dict(source=source["source"],path_id=obj["path_id"],
            object_sha256=obj["object_sha256"],row_ordinal=row["ordinal"],values=v))
    return result

def load_personal_sqlite(db,reference):
    """Use independently decoded SQLite rows only after source/row parity."""
    from bdsp_personal_database import PersonalDataCore
    core=PersonalDataCore(db)
    meta={r[0]:json.loads(r[1]) for r in db.execute("SELECT key,value FROM provenance")}
    source=meta["source"]
    if meta["scope"]!="decoded_serialized_data" or source["git_blob"]!=SOURCE_BLOB:
        raise ValueError("personal database provenance mismatch")
    result={}
    for species,(expected,origin) in sorted(reference.items()):
        if any(source[k]!=origin["source"][k] for k in ("path","git_blob","bytes")):
            raise ValueError("personal source mismatch")
        obj=source["personal_object"]
        if obj["path_id"]!=origin["path_id"] or obj["sha256"]!=origin["object_sha256"]:
            raise ValueError("personal object mismatch")
        rows=core.by_species(species)
        row,=[r for r in rows if r["ordinal"]==origin["row_ordinal"]]
        if any(row[k]!=v for k,v in origin["values"].items()):
            raise ValueError("personal database row mismatch")
        traits=PersonalTraits(row["form_max"],row["sex"],row["initial_friendship"],
            tuple(row["tokusei"+str(i)] for i in (1,2,3)))
        if traits!=expected:raise ValueError("personal trait mismatch")
        result[species]=(traits,origin|dict(sqlite_readback_verified=True))
    return result

def prefix_inputs(config):
    return dict(ec=MASK64,tid=0x12345678,pid=PID_RANDOM,retries=1,
        level=50,guarantees=3,iv=[-1]*6,ability=(0,255)[config])

def segmented_replay(windows,table,dispatch,personal,*,fixed_roaming=False):
    rows=[]
    for species,(traits,provenance) in sorted(personal.items()):
        for seed in ((0,1,2,3,4,5,0x12345678,0xffffffff) if fixed_roaming else (0,1,2,3,4,5,0x12345678,MASK64)):
            for config in (range(26) if fixed_roaming else (0,1)):
                rng=NativeSeededRng(seed);ref=NativeSeededRng(seed)
                if fixed_roaming:
                    from bdsp_native_fixed_roaming_replay import fixed_spec
                    nature=-1 if config==25 else config
                    p=fixed_spec(species,50,255,nature&0xffff,seed,3)
                else:
                    nature=-1
                    p=prefix_inputs(config)
                prefix=generate_prefix(ref,**p)
                middle=resolve_personal_traits(ref,form=0,sex=255,friendship=65535,
                    ability=prefix["ability"],personal=traits)
                tail=generate_tail(ref,nature=nature,friendship=middle["friendship"],
                    height=256,weight=256,dispatch=dispatch)
                obj=bytearray(1024);extra=initialized_metadata(obj)
                for offset,v in ((32,p["ec"]),(40,p["pid"]),(48,p["tid"]),
                    (72,OBJ+ARRAY),(WRAPPER+16,OBJ+INNER)):
                    struct.pack_into("<Q",obj,offset,v)
                struct.pack_into("<H",obj,62,p["level"])
                struct.pack_into("<B",obj,68,p["ability"])
                struct.pack_into("<B",obj,69,p["retries"])
                struct.pack_into("<B",obj,84,p["guarantees"])
                struct.pack_into("<I",obj,ARRAY+24,6)
                struct.pack_into("<6h",obj,ARRAY+32,*p["iv"])
                struct.pack_into("<QQ",obj,INNER+32,rng.s0,rng.s1)
                live={"x19":OBJ,"x20":OBJ+WRAPPER}
                r1,after=execute(windows,START,bytes(obj),(0,0,0),extra_registers=live,
                    stop_before=PREFIX_END,extra_data=extra,trace_sites=(RAW,BOUNDED),instruction_budget=32768)
                actual_prefix=dict(ec=struct.unpack_from("<Q",after,32)[0],pid=struct.unpack_from("<Q",after,40)[0],
                    tid=struct.unpack_from("<Q",after,48)[0],level=struct.unpack_from("<H",after,62)[0],
                    iv=list(struct.unpack_from("<6h",after,ARRAY+32)),ability=after[68],
                    raw_draws=sum(t["site"]==RAW for t in r1["selected_trace"]),
                    bounds=[t["x1"]&MASK32 for t in r1["selected_trace"] if t["site"]==BOUNDED],
                    state=list(struct.unpack_from("<QQ",after,INNER+32)))
                p_ok=r1["status"]=="reached_boundary" and actual_prefix=={k:v for k,v in prefix.items() if k!="duplicate_draws"}
                r2,after=execute(windows,SEX_START,after,(traits.gender_ratio,0,0),
                    extra_registers={"x19":OBJ+WRAPPER},stop_before=(33900920,33900940,33901004),trace_sites=(BOUNDED,))
                actual_sex=r2["return_u32"]
                gender_bounds=[t["x1"]&MASK32 for t in r2["selected_trace"]]
                g_ok=(r2["status"]=="reached_boundary" and actual_sex==middle["sex"] and
                    gender_bounds==middle["bounds"] and list(struct.unpack_from("<QQ",after,INNER+32))==middle["state"])
                obj=bytearray(after)
                struct.pack_into("<h",obj,66,nature)
                struct.pack_into("<I",obj,80,middle["friendship"])
                struct.pack_into("<HH",obj,86,256,256)
                r3,after=execute(windows,NATURE_START,bytes(obj),(0,0,0),extra_registers=live,
                    stop_before=TAIL_END,extra_data={TABLE:table},trace_sites=(BOUNDED,))
                actual_tail=dict(nature=struct.unpack_from("<h",after,66)[0],
                    friendship=struct.unpack_from("<I",after,80)[0],height=struct.unpack_from("<H",after,88)[0],
                    weight=struct.unpack_from("<H",after,86)[0],
                    bounds=[t["x1"]&MASK32 for t in r3["selected_trace"]],
                    state=list(struct.unpack_from("<QQ",after,INNER+32)))
                t_ok=r3["status"]=="reached_boundary" and actual_tail==tail
                rows.append(dict(species=species,seed=hex(seed),config=config,nature_input=nature,provenance=provenance,
                    prefix=actual_prefix,sex=actual_sex,ability_id=middle["ability_id"],tail=actual_tail,
                    prefix_match=p_ok,gender_match=g_ok,tail_match=t_ok,matched=p_ok and g_ok and t_ok,
                    statuses=[r1["status"],r2["status"],r3["status"]]))
    return rows

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rng",type=Path,required=True);p.add_argument("--mapping",type=Path,required=True)
    p.add_argument("--personal-db",type=Path)
    p.add_argument("--fixed-roaming",action="store_true")
    p.add_argument("--personal",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path);g.add_argument("--public-pinned",action="store_true")
    a=p.parse_args();root=a.source.resolve() if a.source else None
    nso=NSO(load(root));nso.dynamic();raw,_=fetch("metadata",root)
    report=json.loads(a.rng.read_text(encoding="utf-8"));mapping=json.loads(a.mapping.read_text(encoding="utf-8"))
    windows=checked_windows(nso,report)
    raw_window,=[r for r in report["rng_primitives"] if r["rva"]==RAW]
    for rva,row in ((FIX,report["iv_region"]),(RAW,raw_window)):
        code=nso.read(rva,row["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=row["sha256"]:raise ValueError("native window identity")
        windows[rva]=code
    h,_=identity_helpers(nso,raw,mapping);windows.update(h)
    h,_=audit_helpers(nso,raw,mapping);windows.update(h)
    _,getters=audit_helpers(nso,raw,mapping,GETTERS)
    personal=load_personal(json.loads(a.personal.read_text(encoding="utf-8")))
    if a.personal_db:
        import sqlite3
        with sqlite3.connect(a.personal_db.resolve().as_uri()+"?mode=ro",uri=True) as db:
            personal=load_personal_sqlite(db,personal)
    table=nso.read(TABLE,6);dispatch,_=size_dispatch(table)
    rows=segmented_replay(windows,table,dispatch,personal,fixed_roaming=a.fixed_roaming)
    expected=416 if a.fixed_roaming else 32
    if a.fixed_roaming:
        if len(rows)!=416 or len({(r["species"],r["seed"],r["nature_input"]) for r in rows})!=416:
            raise ValueError("fixed roaming test matrix coverage")
        for r in rows:
            if r["matched"] and (r["prefix"]["raw_draws"]!=2 or r["prefix"]["ec"]!=int(r["seed"],16)
                or r["tail"]["bounds"]!=([25] if r["nature_input"]==-1 else [])+[129,128,129,128]):
                raise ValueError("fixed roaming RNG consumption drift")
    result=dict(getter_evidence=getters,samples=rows,expected=expected,fixed_roaming=a.fixed_roaming,matched=sum(r["matched"] for r in rows),
        source_rows_verified=True,sqlite_readback_verified=a.personal_db is not None,synthetic_caller_inputs=True,segmented_native_execution=True,
        native_lookup_verified=False,full_generator_verified=False,roaming_save_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ("samples","getter_evidence")}|
        {"getter_windows":[{k:v for k,v in g.items() if k!="operands"} for g in getters],
         "failures":[r for r in rows if not r["matched"]][:3]},sort_keys=True),flush=True)
    if result["matched"]!=expected:raise ValueError("real personal-row segmented differential failed")
if __name__=="__main__":main()
