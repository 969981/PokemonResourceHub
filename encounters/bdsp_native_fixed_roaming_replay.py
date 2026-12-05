"""Replay the original fixed roaming InitialSpec assignment and RNG prefix.

Uses identity-checked original subregions and synthetic allocation/live-ins.
No assertion patching, runtime allocator stub, or capture PID conversion claim.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,BOUNDED,execute,checked_windows
from bdsp_native_seeded_rng import NativeSeededRng
from bdsp_native_generator_core import generate_prefix
from bdsp_native_identity_replay import FIX,RAW,START,MASK64,MASK32,audit_helpers
from bdsp_native_pid_replay import PID_RANDOM,initialized_metadata
from bdsp_native_iv_replay import ARRAY,WRAPPER,INNER
from bdsp_native_ability_replay import END

ROOT=46389568
CTOR=33890768
HASHES={ROOT:"c443e6a6e06156531e5d07091ceff6511b4de805e57cb8b3c4e2968e63973f23",
    CTOR:"3359f68394b330f89e00fe8946d826729d549173bd651ea48a3e998c81ba271e"}
ROOT_METADATA=0x4b7ba20
CTOR_METADATA=0x4b7a748

def fixed_spec(species,level,sex,nature,seed,count):
    if not 0<=seed<=MASK32 or not 0<=level<=65535 or not 0<=count<=5:
        raise ValueError("unsupported roaming inputs")
    return dict(ec=seed,tid=MASK64,pid=PID_RANDOM,retries=1,level=max(1,min(level,100)),
        guarantees=count,iv=[-1]*6,ability=255)

def load_windows(nso,save_report,rng_report,raw,mapping):
    chain=save_report["fix_parameter_chain"]
    if [p["name"] for p in chain["signature"]["parameters"]]!=["monsNo","level","hp","sex","seikaku","sick","random","talentVNum"]:
        raise ValueError("fixed parameter signature drift")
    windows=checked_windows(nso,rng_report)
    for rva,digest in HASHES.items():
        w,=[r for r in save_report["windows"] if r["rva"]==rva]
        code=nso.read(rva,w["window_bytes"])
        if w["sha256"]!=digest or hashlib.sha256(code).hexdigest()!=digest:
            raise ValueError("fixed spec original window drift")
        windows[rva]=code
    raw_window,=[r for r in rng_report["rng_primitives"] if r["rva"]==RAW]
    for rva,w in ((FIX,rng_report["iv_region"]),(RAW,raw_window)):
        code=nso.read(rva,w["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=w["sha256"]:raise ValueError("original prefix identity")
        windows[rva]=code
    helpers,_=audit_helpers(nso,raw,mapping)
    windows.update(helpers)
    return windows

def replay(windows):
    rows=[]
    for species in (481,488):
        for seed in (0,1,2,3,0x12345678,0x80000000,0xfffffffe,0xffffffff):
            for level in (0,1,50,100,101,65535):
                sex=255;nature=65535;count=3
                params=fixed_spec(species,level,sex,nature,seed,count)
                obj=bytearray(1024)
                # Constructor scalar defaults, stop before array allocation.
                r,after=execute(windows,33890832,bytes(obj),(0,0,0),
                    extra_registers={"x19":OBJ},stop_before=33890920,
                    extra_data={CTOR_METADATA:bytes(8)})
                defaults=(r["status"]=="reached_boundary" and
                    struct.unpack_from("<QQQ",after,32)==(MASK64,PID_RANDOM,MASK64)
                    and after[68:70]==bytes((255,1)) and struct.unpack_from("<I",after,80)[0]==65535
                    and struct.unpack_from("<HH",after,86)==(256,256))
                # Level clamp and explicit InitialSpec field assignments.
                rlevel,_=execute(windows,46389664,after,(0,0,0),
                    extra_registers={"x26":level},stop_before=46389688,capture_registers=("x27",))
                clamped=rlevel["captured_registers"]["x27"]&0xffff
                rstore,after=execute(windows,46389716,after,(0,0,0),
                    extra_registers={"x26":OBJ,"x27":clamped,"x25":species,"x24":sex,
                        "x23":nature,"x22":seed,"x21":count},
                    stop_before=46389760,extra_data={ROOT_METADATA:bytes(8)})
                assignments=(rstore["status"]=="reached_boundary" and rlevel["status"]=="reached_boundary"
                    and clamped==params["level"] and struct.unpack_from("<Q",after,16)[0]==seed
                    and after[24]==1 and struct.unpack_from("<Q",after,32)[0]==seed
                    and struct.unpack_from("<I",after,56)[0]==species
                    and struct.unpack_from("<HHH",after,62)==(clamped,sex,nature) and after[84]==count)
                # Previously accepted RNG seed expansion and array initialization;
                # continue the original FixInitSpec prefix from its verified boundary.
                obj=bytearray(after);extra=initialized_metadata(obj)
                rng=NativeSeededRng(seed);ref=NativeSeededRng(seed)
                struct.pack_into("<Q",obj,72,OBJ+ARRAY)
                struct.pack_into("<Q",obj,WRAPPER+16,OBJ+INNER)
                struct.pack_into("<I",obj,ARRAY+24,6)
                struct.pack_into("<6h",obj,ARRAY+32,*params["iv"])
                struct.pack_into("<QQ",obj,INNER+32,rng.s0,rng.s1)
                expected=generate_prefix(ref,**params)
                rp,after=execute(windows,START,bytes(obj),(0,0,0),
                    extra_registers={"x19":OBJ,"x20":OBJ+WRAPPER},extra_data=extra,
                    stop_before=END,trace_sites=(RAW,BOUNDED),instruction_budget=32768)
                actual=dict(ec=struct.unpack_from("<Q",after,32)[0],pid=struct.unpack_from("<Q",after,40)[0],
                    tid=struct.unpack_from("<Q",after,48)[0],level=struct.unpack_from("<H",after,62)[0],
                    iv=list(struct.unpack_from("<6h",after,ARRAY+32)),ability=after[68],
                    raw_draws=sum(t["site"]==RAW for t in rp["selected_trace"]),
                    bounds=[t["x1"]&MASK32 for t in rp["selected_trace"] if t["site"]==BOUNDED],
                    state=list(struct.unpack_from("<QQ",after,INNER+32)))
                wanted={k:v for k,v in expected.items() if k!="duplicate_draws"}
                first=NativeSeededRng(seed)
                fake_tid,pid=first.next_uint(),first.next_uint()
                prefix=(rp["status"]=="reached_boundary" and actual==wanted
                    and actual["tid"]==fake_tid and actual["pid"]==pid and actual["raw_draws"]==2)
                rows.append(dict(species=species,seed=hex(seed),input_level=level,defaults_match=defaults,
                    assignments_match=assignments,prefix_match=prefix,actual=actual,expected=wanted,
                    statuses=[r["status"],rlevel["status"],rstore["status"],rp["status"]],
                    matched=defaults and assignments and prefix))
    return rows

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path)
    for name in ("save","rng","mapping","output"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args();root=a.source.resolve() if a.source else None
    nso=NSO(load(root));nso.dynamic();raw,_=fetch("metadata",root)
    def read(path):return json.loads(path.read_text(encoding="utf-8"))
    windows=load_windows(nso,read(a.save),read(a.rng),raw,read(a.mapping))
    rows=replay(windows)
    report=dict(samples=rows,expected=96,matched=sum(r["matched"] for r in rows),
        constructor_scalar_defaults_matches=sum(r["defaults_match"] for r in rows),
        fixed_assignment_matches=sum(r["assignments_match"] for r in rows),
        fake_tid_pid_prefix_matches=sum(r["prefix_match"] for r in rows),
        synthetic_allocation=True,seed_expansion_composed=True,
        native_capture_pid_verified=False,full_generator_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in report.items() if k!="samples"}|
        {"failures":[r for r in rows if not r["matched"]][:3]},sort_keys=True),flush=True)
    if report["matched"]!=96:raise ValueError("fixed roaming prefix differential failed")
if __name__=="__main__":main()
