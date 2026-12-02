"""Native RareType correction arithmetic, separate from capture ownership.

Original helper is run to its BFI boundary or normal-color tail branch.
Synthetic initialized metadata is explicit; no runtime assertion is bypassed.
"""
import argparse
import hashlib
import json
from pathlib import Path
from bdsp_native_rng_replay import execute
from bdsp_native_pid_replay import initialized_metadata,correct_normal
from bdsp_native_identity_replay import shiny_xor

ROOT=38460640
HASH="b4b64d5022a6f21d399e000368a01c0e37b460342716dd681a6595cff443131b"
BFI_END=38460752
NORMAL_TAIL=38460876
FLAG=0x4cc2564
CLASSIFIER=38460352
CLASSIFIER_HASH="29141d45d3585398e2ca36f417e771719755c333afcfc355b0560cc04fefb7d1"

WRAPPER=38460176
WRAPPER_HASH="73160f0513de3919c02fa0626be17945456d11c0a4411d6e9a7493b3830f8a23"

def rare_type(xor):
    if xor==0:return 2
    if xor<16:return 1
    return 0

def versioned_rare_type(tid,pid,version,event):
    if type(event) is not bool:raise ValueError("event flag must be boolean")
    kind=rare_type(shiny_xor(tid,pid))
    return 2 if kind and (version==34 or event) else kind

def wrapper_replay(windows):
    rows=[]
    for tid,pid,kind in vectors():
        if kind!=0:continue
        for version in (0,33,34,35,48,49):
            for event in (False,True):
                obj=bytearray(1024);extra=initialized_metadata(obj)
                extra[0x4cc2591]=b"\x01"
                # Enter after the wrapper's metadata initialization with
                # preserved arguments in the original callee-saved registers.
                # Stop before RET: synthetic wrapper stack is not a real caller.
                r,_=execute(windows,38460280,bytes(obj),(0,0,0),
                    extra_registers={"x19":int(event),"x20":version,"x21":pid,"x22":tid},
                    extra_data=extra,stop_before=38460340,entry_stack_bytes=0x40)
                expected=versioned_rare_type(tid,pid,version,event)
                rows.append(dict(tid=tid,pid=pid,version=version,event=event,expected=expected,
                    actual=r["return_u32"],status=r["status"],
                    matched=r["status"]=="reached_boundary" and r["boundary_rva"]==38460340
                    and r["return_u32"]==expected))
    return rows

def force_type(tid,pid,kind):
    if kind not in (0,1,2):raise ValueError("unsupported original type")
    if kind==0:return correct_normal(tid,pid)
    lo=pid&0xffff
    high=((tid>>16)^tid^lo^(1 if kind==1 else 0))&0xffff
    return high<<16|lo

def preserve_type(fake_tid,pid,actual_tid):
    kind=rare_type(shiny_xor(fake_tid,pid))
    if kind==rare_type(shiny_xor(actual_tid,pid)):return pid
    return force_type(actual_tid,pid,kind)

def vectors():
    # Deliberately cover square, star and nonshiny inputs, including boundaries.
    for tid in (0,0x12345678,0xffffffff,0x80000000):
        for low in (0,1,0x1234,0xffff):
            for xor in (0,1,15,16,0xffff):
                hi=((tid>>16)^tid^low^xor)&0xffff
                pid=(hi<<16)|low
                for kind in (0,1,2):
                    yield tid,pid,kind

def replay(windows):
    rows=[]
    for tid,pid,kind in vectors():
        obj=bytearray(1024);extra=initialized_metadata(obj)
        extra[FLAG]=b"\x01"
        r,_=execute(windows,ROOT,bytes(obj),(tid,pid,kind),extra_data=extra,
            stop_before=(BFI_END,NORMAL_TAIL),capture_registers=("x19","x0","x1"))
        expected=force_type(tid,pid,kind)
        if kind==0:
            # Original tail branch delegates to previously accepted normal helper.
            actual=None
            matched=(r["status"]=="reached_boundary" and r["boundary_rva"]==NORMAL_TAIL
                and r["captured_registers"]["x0"]&0xffffffff==tid
                and r["captured_registers"]["x1"]&0xffffffff==pid)
        else:
            actual=r["captured_registers"]["x19"]&0xffffffff
            matched=(r["status"]=="reached_boundary" and r["boundary_rva"]==BFI_END
                and actual==expected and rare_type(shiny_xor(tid,actual))==kind)
        rows.append(dict(tid=tid,pid=pid,type=kind,expected=expected,actual=actual,
            status=r["status"],boundary=r["boundary_rva"],matched=matched))
    return rows

def classifier_replay(windows):
    rows=[]
    # Check every XOR boundary in the same 80 TID/PID pairs as force_type.
    for tid,pid,kind in vectors():
        if kind!=0:continue
        obj=bytearray(1024);extra=initialized_metadata(obj)
        extra[0x4cc2591]=b"\x01"
        r,_=execute(windows,CLASSIFIER,bytes(obj),(tid,pid,0),extra_data=extra)
        expected=rare_type(shiny_xor(tid,pid))
        rows.append(dict(tid=tid,pid=pid,xor=shiny_xor(tid,pid),expected=expected,
            actual=r["return_u32"],status=r["status"],
            matched=r["status"]=="returned" and r["return_u32"]==expected))
    return rows

def main():
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path);p.add_argument("--save",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();nso=NSO(load(a.source.resolve() if a.source else None))
    save=json.loads(a.save.read_text(encoding="utf-8"))
    w,=[w for w in save["windows"] if w["rva"]==ROOT]
    code=nso.read(ROOT,w["window_bytes"])
    if len(code)!=240 or hashlib.sha256(code).hexdigest()!=HASH or w["sha256"]!=HASH:
        raise ValueError("RareType original window identity")
    classifier,=[w for w in save["windows"] if w["rva"]==CLASSIFIER]
    classifier_code=nso.read(CLASSIFIER,classifier["window_bytes"])
    if classifier["sha256"]!=CLASSIFIER_HASH or hashlib.sha256(classifier_code).hexdigest()!=CLASSIFIER_HASH:
        raise ValueError("RareType classifier identity drift")
    wrapper,=[w for w in save["windows"] if w["rva"]==WRAPPER]
    wrapper_code=nso.read(WRAPPER,wrapper["window_bytes"])
    if wrapper["sha256"]!=WRAPPER_HASH or hashlib.sha256(wrapper_code).hexdigest()!=WRAPPER_HASH:
        raise ValueError("RareType wrapper identity drift")
    wrapped=wrapper_replay({WRAPPER:wrapper_code,CLASSIFIER:classifier_code})
    classifications=classifier_replay({CLASSIFIER:classifier_code})
    rows=replay({ROOT:code})
    report=dict(samples=rows,classifier_samples=classifications,classifier_expected=80,
        wrapper_samples=wrapped,wrapper_expected=960,wrapper_matches=sum(r["matched"] for r in wrapped),
        classifier_matches=sum(r["matched"] for r in classifications),expected=240,matched=sum(r["matched"] for r in rows),
        normal_tail_matches=sum(r["matched"] and r["type"]==0 for r in rows),
        bfi_matches=sum(r["matched"] and r["type"]!=0 for r in rows),
        native_assertion_return_verified=False,native_capture_pid_verified=False,
        synthetic_initialized_metadata=True)
    with a.output.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in report.items() if k not in ("samples","classifier_samples","wrapper_samples")}|
        {"failures":[r for r in rows if not r["matched"]][:5]},sort_keys=True),flush=True)
    if report["matched"]!=240:raise ValueError("RareType arithmetic differential")
    if report["classifier_matches"]!=80:raise ValueError("RareType classifier differential")
    if report["wrapper_matches"]!=960:raise ValueError("RareType version/event wrapper differential")
if __name__=="__main__":main()
