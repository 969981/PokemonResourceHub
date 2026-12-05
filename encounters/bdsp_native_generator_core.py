"""Composable BDSP seeded InitialSpec prefix, with continuous native differential.

The supported prefix stops before species-dependent form/gender processing.
Forced PID modes and full IL2CPP initialization are deliberately excluded.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from bdsp_native_rng_replay import OBJ,BOUNDED,execute,checked_windows
from bdsp_native_seeded_rng import NativeSeededRng
from bdsp_native_identity_replay import FIX,RAW,RARE,START,MASK32,MASK64,audit_helpers
from bdsp_native_pid_replay import PID_RANDOM,identity_reference,initialized_metadata
from bdsp_native_iv_replay import ARRAY,WRAPPER,INNER,generate_iv
from bdsp_native_ability_replay import END,ability_index

def generate_prefix(rng,*,ec,tid,pid,retries,level,guarantees,iv,ability):
    if ec not in (MASK64,) and not 0<=ec<=MASK32:raise ValueError("EC")
    if tid not in (MASK64,) and not 0<=tid<=MASK32:raise ValueError("ID")
    if pid!=PID_RANDOM and not 0<=pid<=MASK32:raise ValueError("unsupported PID mode")
    if not 0<=retries<=255 or not 0<=level<=65535:raise ValueError("retry/level")
    if not 0<=guarantees<=5 or len(iv)!=6 or any(v not in range(-1,32) for v in iv):
        raise ValueError("unsupported IV input")
    if ability not in (0,1,2,254,255):raise ValueError("unsupported ability input")
    ec_out,tid_out,pid_out,pid_draws=identity_reference(rng,ec,tid,pid,retries)
    raw_draws=int(ec==MASK64)+int(tid==MASK64)+len(pid_draws)
    iv_out=generate_iv(rng,guarantees,iv)
    ability_out,ability_bounds=ability_index(rng,ability)
    return dict(ec=ec_out,tid=tid_out,pid=pid_out,level=min(level,100),
        iv=iv_out["iv"],ability=ability_out,raw_draws=raw_draws,
        bounds=iv_out["draw_bounds"]+ability_bounds,
        state=[rng.s0,rng.s1],duplicate_draws=iv_out["duplicate_draws"])

def cases():
    for seed in (0,1,2,3,0x12345678,MASK64):
        probe=NativeSeededRng(seed);first=probe.next_uint();second=probe.next_uint()
        for ec,tid,pid,retries in ((MASK64,MASK64,PID_RANDOM,1),
            (0,first,PID_RANDOM,4),(0,second,PID_RANDOM,4),(123,456,789,0)):
            for count in (0,3,5):
                for ability in (0,254,255):
                    yield seed,dict(ec=ec,tid=tid,pid=pid,retries=retries,
                        level=101 if count==5 else 50,guarantees=count,
                        iv=[31,-1,12,-1,8,-1] if count==0 else [-1]*6,ability=ability)

def replay(windows):
    rows=[]
    for seed,params in cases():
        rng=NativeSeededRng(seed);ref=NativeSeededRng(seed)
        expected=generate_prefix(ref,**params)
        obj=bytearray(1024);extra=initialized_metadata(obj)
        for offset,value in ((32,params["ec"]),(40,params["pid"]),(48,params["tid"]),
            (72,OBJ+ARRAY),(WRAPPER+16,OBJ+INNER)):
            struct.pack_into("<Q",obj,offset,value)
        struct.pack_into("<H",obj,62,params["level"])
        struct.pack_into("<B",obj,68,params["ability"])
        struct.pack_into("<B",obj,69,params["retries"])
        struct.pack_into("<B",obj,84,params["guarantees"])
        struct.pack_into("<I",obj,ARRAY+24,6)
        struct.pack_into("<6h",obj,ARRAY+32,*params["iv"])
        struct.pack_into("<QQ",obj,INNER+32,rng.s0,rng.s1)
        r,after=execute(windows,START,bytes(obj),(0,0,0),
            extra_registers={"x19":OBJ,"x20":OBJ+WRAPPER},
            extra_data=extra,stop_before=END,trace_sites=(RAW,BOUNDED),
            instruction_budget=32768)
        trace=r["selected_trace"]
        actual=dict(ec=struct.unpack_from("<Q",after,32)[0],pid=struct.unpack_from("<Q",after,40)[0],
            tid=struct.unpack_from("<Q",after,48)[0],level=struct.unpack_from("<H",after,62)[0],
            iv=list(struct.unpack_from("<6h",after,ARRAY+32)),ability=after[68],
            raw_draws=sum(t["site"]==RAW for t in trace),
            bounds=[t["x1"]&MASK32 for t in trace if t["site"]==BOUNDED],
            state=list(struct.unpack_from("<QQ",after,INNER+32)))
        wanted={k:v for k,v in expected.items() if k!="duplicate_draws"}
        rows.append(dict(seed=hex(seed),inputs=params,actual=actual,expected=wanted,
            duplicate_draws=expected["duplicate_draws"],status=r["status"],last_rva=r["last_rva"],
            matched=r["status"]=="reached_boundary" and r["boundary_rva"]==END and actual==wanted))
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
    report=json.loads(a.rng.read_text(encoding="utf-8"))
    windows=checked_windows(nso,report)
    raw_window,=[r for r in report["rng_primitives"] if r["rva"]==RAW]
    for rva,row in ((FIX,report["iv_region"]),(RAW,raw_window)):
        code=nso.read(rva,row["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=row["sha256"]:raise ValueError("window hash mismatch")
        windows[rva]=code
    helpers,_=audit_helpers(nso,raw,json.loads(a.mapping.read_text(encoding="utf-8")))
    windows.update(helpers)
    rows=replay(windows)
    result=dict(samples=rows,expected=216,matched=sum(r["matched"] for r in rows),
        duplicates=sum(r["matched"] and r["duplicate_draws"]>0 for r in rows),
        prefix_only=True,synthetic_initialized_metadata=True,full_generator_verified=False,
        forced_modes_verified=False,personal_lookup_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k!="samples"}|
        {"failures":[r for r in rows if not r["matched"]][:5]},sort_keys=True),flush=True)
    if result["matched"]!=216 or not result["duplicates"]:raise ValueError("native prefix differential failed")
if __name__=="__main__":main()
