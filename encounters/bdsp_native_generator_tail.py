"""Compose accepted traits using an explicit PersonalData boundary.

Native differential covers nature, fixed friendship, height and weight as one
continuous region. Form, gender and friendship lookups are not stubbed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from dataclasses import dataclass
from bdsp_native_rng_replay import OBJ,BOUNDED,execute,checked_windows
from bdsp_native_seeded_rng import NativeSeededRng
from bdsp_native_iv_replay import FIX,WRAPPER,INNER
from bdsp_native_traits_replay import audit_helpers,nature_reference,NATURE_START
from bdsp_native_size_gender_replay import TABLE,size_dispatch,size_reference,gender_reference

END=33898792
@dataclass(frozen=True)
class PersonalTraits:
    # Caller-supplied values, not proof of native lookup.
    form_count:int
    gender_ratio:int
    base_friendship:int
    abilities:tuple
    def __post_init__(self):
        if not 1<=self.form_count<=255 or not 0<=self.gender_ratio<=255:
            raise ValueError("invalid personal ratio/form count")
        if not 0<=self.base_friendship<=255 or len(self.abilities)!=3 or any(not 0<=v<=65535 for v in self.abilities):
            raise ValueError("invalid friendship/abilities")

def generate_tail(rng,*,nature,friendship,height,weight,dispatch):
    if friendship==65535 or not 0<=friendship<=0xffffffff:
        raise ValueError("fixed friendship required; personal lookup unresolved")
    n,b1=nature_reference(rng,nature)
    h,b2=size_reference(rng,height,dispatch)
    w,b3=size_reference(rng,weight,dispatch)
    return dict(nature=n,friendship=friendship,height=h,weight=w,
        bounds=b1+b2+b3,state=[rng.s0,rng.s1])

def resolve_personal_traits(rng,*,form,sex,friendship,ability,personal):
    """Boundary adapter for a caller-supplied resolved species/form row.

    Random form must be resolved separately, because its selected form can
    change the applicable personal row. Fixed-sex correction remains static.
    """
    if not 0<=form<personal.form_count:raise ValueError("resolved fixed form required")
    if sex not in (0,1,2,255):raise ValueError("unsupported sex")
    if not 0<=friendship<=0xffffffff or not 0<=ability<3:raise ValueError("unsupported input")
    if sex==255:
        sex,bounds=gender_reference(rng,personal.gender_ratio)
    else:
        sex={0:0,254:1,255:2}.get(personal.gender_ratio,0 if sex==2 else sex)
        bounds=[]
    return dict(form=form,sex=sex,friendship=personal.base_friendship if friendship==65535 else friendship,
        ability_id=personal.abilities[ability],bounds=bounds,state=[rng.s0,rng.s1],
        lookup_verified=False,fixed_gender_correction_dynamic_verified=False)

def replay(windows,table,dispatch):
    rows=[]
    for seed in (0,1,2,3,0x12345678,0xffffffffffffffff):
        for nature in (-1,0,24):
            for friendship in (0,70,255):
                for height,weight in ((0,255),(256,256),(257,261),(258,260),(259,256),(255,257)):
                    rng=NativeSeededRng(seed);ref=NativeSeededRng(seed)
                    expected=generate_tail(ref,nature=nature,friendship=friendship,height=height,weight=weight,dispatch=dispatch)
                    obj=bytearray(512)
                    struct.pack_into("<h",obj,66,nature)
                    struct.pack_into("<I",obj,80,friendship)
                    struct.pack_into("<HH",obj,86,weight,height)
                    struct.pack_into("<Q",obj,WRAPPER+16,OBJ+INNER)
                    struct.pack_into("<QQ",obj,INNER+32,rng.s0,rng.s1)
                    r,after=execute(windows,NATURE_START,bytes(obj),(0,0,0),
                        extra_registers={"x19":OBJ,"x20":OBJ+WRAPPER},stop_before=END,
                        extra_data={TABLE:table},trace_sites=(BOUNDED,))
                    actual=dict(nature=struct.unpack_from("<h",after,66)[0],
                        friendship=struct.unpack_from("<I",after,80)[0],
                        height=struct.unpack_from("<H",after,88)[0],
                        weight=struct.unpack_from("<H",after,86)[0],
                        bounds=[t["x1"]&0xffffffff for t in r["selected_trace"]],
                        state=list(struct.unpack_from("<QQ",after,INNER+32)))
                    rows.append(dict(seed=hex(seed),input=[nature,friendship,height,weight],
                        expected=expected,actual=actual,status=r["status"],last_rva=r["last_rva"],
                        matched=r["status"]=="reached_boundary" and r["boundary_rva"]==END and actual==expected))
    return rows

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rng",type=Path,required=True);p.add_argument("--mapping",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path);g.add_argument("--public-pinned",action="store_true")
    a=p.parse_args();root=a.source.resolve() if a.source else None
    nso=NSO(load(root));nso.dynamic();raw,_=fetch("metadata",root)
    report=json.loads(a.rng.read_text(encoding="utf-8"));windows=checked_windows(nso,report)
    iv=report["iv_region"];code=nso.read(FIX,iv["window_bytes"])
    if hashlib.sha256(code).hexdigest()!=iv["sha256"]:raise ValueError("FixInitSpec identity")
    windows[FIX]=code
    helpers,_=audit_helpers(nso,raw,json.loads(a.mapping.read_text(encoding="utf-8")))
    windows.update(helpers)
    table=nso.read(TABLE,6);dispatch,_=size_dispatch(table)
    rows=replay(windows,table,dispatch)
    result=dict(samples=rows,expected=324,matched=sum(r["matched"] for r in rows),
        native_lookup_verified=False,full_generator_verified=False,fixed_friendship_only=True)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k!="samples"}|
        {"failures":[r for r in rows if not r["matched"]][:5]},sort_keys=True),flush=True)
    if result["matched"]!=324:raise ValueError("native tail differential failed")
if __name__=="__main__":main()
