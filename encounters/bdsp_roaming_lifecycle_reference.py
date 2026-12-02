"""Original roaming lifecycle evidence and narrow event-boundary reference.

Numeric record states are preserved; enum names and full battle outcome
dispatch are not inferred. No save writer or engine RNG is provided.
"""
import argparse
import json
from pathlib import Path

# Names describe the observed predicates, not original enum labels.
def active(encount):
    return encount==1

def event_add_permitted(encount):
    return encount!=3

def league_regenerates(encount):
    return encount==2

def walk_dispatch(walk):
    if type(walk) is not bool:raise ValueError("walk must be boolean")
    return ("NextZone",) if walk else ()

def fly_dispatch():
    return ("RandomZoneAll","PlayerEqualZoneNextZone")

def league_state(encount):
    return 1 if league_regenerates(encount) else encount

ANCHORS={
24743104:("101a12eed433ea956db9ff2f3756bfb255e1dcbde4177770b0d38444ca0fbbfc",{
24743140:("mov","w20, w1"),24746204:("tbz","w20, #0, #0x1799930"),24746208:("mov","x0, xzr")}),
24785936:("15c817ee8b8397bda9f9be53828aed0da2ba8cfbe9cd3beef89867d94484d6ac",{
24786096:("mov","x0, xzr"),24786104:("mov","w0, w19"),24786108:("mov","x1, xzr")}),
32543168:("dbc23eae7a98583aaac8e227acb8c149283c86ecd9c3bd09de90ad9ff51bb53d",{
32543292:("add","x8, x8, x9, lsl #5"),32543296:("ldrb","w8, [x8, #0x3c]"),
32543300:("cmp","w8, #3"),32543308:("cset","w0, ne")}),
32545424:("38e50f15b80ba42ca291392cb0742654d8c20f717838cdf738198955a946653e",{
32545668:("ldrb","w8, [x8, x23]"),32545672:("cmp","w8, #2"),
32545676:("b.ne","#0x1f09b14"),32545796:("mov","w1, #1"),32545880:("strb","w26, [x8, x23]"),
32545532:("mov","w26, #1")}),
46654096:("2d6e8d27cff91d7e5ca725164e0845038c51e2d8f258a392158f9896dc642da4",{
46654260:("tbz","w0, #0, #0x2c7e3ec"),46654404:("mov","w1, #1"),
46654420:("mov","w1, #1"),46654432:("mov","w0, w20")}),
46383280:("4765b24e0e609113c93a9a1d66f4f8923645b4added6cd887bc5bcc9e7060d1b",{
46384604:("mov","x0, x23"),46384920:("tbz","w0, #0, #0x2c3c78c"),
46385020:("mov","w1, #3"),46385948:("tbz","w0, #0, #0x2c3cb90"),
46386048:("mov","w1, #2"),46386360:("tbz","w0, #0, #0x2c3cd10"),
46386396:("mov","w1, wzr")}),
32547168:("00410f338498ba76aec8d8f9d9b7cef38727985b791e379a0906423991f3cb89",{
32547196:("mov","w19, w0"),32547320:("cmp","w0, w19"),32547324:("b.ne","#0x1f0a1b8")}),
32541536:("8f26bb3acc266de06a504a515806b897eb8d447dacaedc8b1a3cd5214eb11a6a",{
32541804:("tbz","w20, #0, #0x1f08c78"),32541808:("mov","w0, #0x3e7"),
32541832:("str","w0, [x8, #0x30]")})}
CALLS={
24743104:{24746212:32544704},
24785936:{24786100:32543568,24786112:32544096},
32545424:{32545780:46377280,32545800:32541536,32545884:32543728},
46654096:{46654256:32543168,46654380:46377280,46654412:32542992,46654428:32541536,46654440:32543344},
46383280:{46384612:47122416,46384916:47141728,46385032:32542992,46385944:47141728,46386060:32542992,
46386356:47141728,46386392:33904368,46386404:32541536,46386436:47114832,46386444:32547168},
32547168:{32547316:32545200,32547332:32543728},
32541536:{32541824:33831280}}

def verify_lifecycle(report):
    windows={w["rva"]:w for w in report["windows"]}
    operands=calls=0
    for entry,(digest,anchors) in ANCHORS.items():
        w=windows[entry]
        if w["sha256"]!=digest:raise ValueError("lifecycle window identity drift")
        ops={i["site"]:(i["operation"],i["operands"]) for i in w["operands"]}
        for site,expected in anchors.items():
            if ops.get(site)!=expected:raise ValueError(f"lifecycle operand drift at {site}")
            operands+=1
        seen={r["site"]:r["target"] for r in w["direct_calls"]}
        for site,target in CALLS.get(entry,{}).items():
            if seen.get(site)!=target:raise ValueError(f"lifecycle call drift at {site}")
            calls+=1
    sig,=[a for a in windows[24743104]["aliases"] if a["name"]=="OnZoneChange"]
    if [p["name"] for p in sig["parameters"]]!=["walk"]:raise ValueError("walk parameter drift")
    refs={(r["site"],r["target"]) for r in report["references"]}
    triggers={(28006584,32545424),(24765008,32543728),(24788576,32543728),(24782384,32543568)}
    if not triggers<=refs:raise ValueError("trigger reference drift")
    return dict(operand_matches=operands,call_matches=calls,additional_trigger_refs=len(triggers),
        walk_dispatch_static_verified=True,league_state_2_to_1_static_verified=True,
        native_state_enum_verified=False,complete_battle_dispatch_verified=False,
        full_runtime_lifecycle_verified=False)

def replay_predicates(report):
    from bdsp_nso_codegen import NSO,load
    from bdsp_native_rng_replay import OBJ,execute
    import hashlib
    nso=NSO(load(None))
    windows={}
    for w in report["windows"]:
        if w["rva"] not in (32543168,32545424,24743104):continue
        code=nso.read(w["rva"],w["window_bytes"])
        if hashlib.sha256(code).hexdigest()!=w["sha256"]:raise ValueError("original predicate window drift")
        windows[w["rva"]]=code
    counts={"event_add":0,"league":0,"walk":0}
    for state in range(256):
        obj=bytearray(128);obj[0x3c]=state
        r,_=execute(windows,32543296,bytes(obj),(0,0,0),extra_registers={"x8":OBJ},
            stop_before=32543312,entry_stack_bytes=0x70)
        if r["status"]!="reached_boundary" or r["return_u32"]!=int(event_add_permitted(state)):
            raise ValueError(f"native event add predicate mismatch at {state}: {r}")
        counts["event_add"]+=1
        r,_=execute(windows,32545668,bytes(obj),(0,0,0),extra_registers={"x8":OBJ,"x23":0x3c},
            stop_before=(32545556,32545680))
        if r["status"]!="reached_boundary" or r["boundary_rva"]!=(32545680 if league_regenerates(state) else 32545556):
            raise ValueError(f"native league predicate mismatch at {state}: {r}")
        counts["league"]+=1
    for walk in (False,True):
        r,_=execute(windows,24746204,bytes(128),(0,0,0),extra_registers={"x20":int(walk)},
            stop_before=(24746208,24746288))
        if r["status"]!="reached_boundary" or r["boundary_rva"]!=(24746208 if walk else 24746288):
            raise ValueError("native walk predicate mismatch")
        counts["walk"]+=1
    return dict(predicate_matches=counts,total=sum(counts.values()),synthetic_inputs=True,
        native_lifecycle_runtime_verified=False)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save",type=Path,required=True);a=p.parse_args()
    report=json.loads(a.save.read_text())
    print(json.dumps(verify_lifecycle(report),sort_keys=True),flush=True)
    print(json.dumps(replay_predicates(report),sort_keys=True),flush=True)
