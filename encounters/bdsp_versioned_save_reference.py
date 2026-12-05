"""Validate the recovered original version table and trace inline index sources.

The original table is pinned by initializer SHA-256. Native lookup uses
synthetic class pointers, and the checksum reference is read-only.
"""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path
import re
import struct
from bdsp_roaming_hash_index_audit import HASH_OFFSET,HASH_LENGTH,verify_reference,window
from bdsp_native_rng_replay import OBJ,execute
from bdsp_roaming_save_identity import cross_image_entries,inspect
from bdsp_save_version_length_audit import FAIL

LENGTHS=(956456,957416,971096,971144,971144,972416,973856,973856,973856,973856,
         973856,973856,973856,978316,978316,979108)
BASE=37
TABLE_HASH="b8df6b896d10b1e020449659a53bee85f66af84a7690507a5b25697071176beb"
SOURCES=((24761616,24764332,24764428),(24786208,24787888,24787996))
def size_for_version(v):
    if type(v) is not int or not BASE<=v<BASE+len(LENGTHS):raise ValueError("unsupported save version")
    return LENGTHS[v-BASE]

def verify_versioned(data):
    """Strict reference, not a recovered outer file-container parser."""
    if len(data)<4:raise ValueError("truncated header")
    version=struct.unpack_from("<I",data)[0]
    length=size_for_version(version)
    if len(data)!=length:raise ValueError("strict length mismatch")
    return verify_reference(data,length)

def pin(prior):
    if not prior["static_initializer_data_verified"]:raise ValueError("initializer not verified")
    rows=prior["binary_size"]["values"]
    if [(r["version"],r["length"]) for r in rows]!=list(zip(range(BASE,BASE+16),LENGTHS)):
        raise ValueError("version table drift")
    payload=struct.pack("<16I",*LENGTHS)
    if hashlib.sha256(payload).hexdigest()!=TABLE_HASH or prior["binary_size"]["data_sha256"]!=TABLE_HASH:
        raise ValueError("initializer data identity")
    const={r["name"]:r["value"] for r in prior["literal_constants"]}
    for k,v in (("CURRENT_VERSION",52),("LAUNCH_VERSION",37),("SAVEDATA_HASH_ADDR",HASH_OFFSET),("SAVEDATA_HASH_SIZE",HASH_LENGTH)):
        if const.get(k)!=v:raise ValueError("constant drift")
    return payload

def native_lookup(nso,row,payload):
    out=[]
    for version in (36,*range(37,53),53,0x7fffffff):
        obj=bytearray(768)
        struct.pack_into("<Q",obj,0xb8,OBJ+0x100)
        struct.pack_into("<Q",obj,0x100,OBJ+0x180)
        struct.pack_into("<I",obj,0x198,16)
        obj[0x1a0:0x1e0]=payload
        accepted=BASE<=version<BASE+16
        expected=size_for_version(version) if accepted else None
        r,after=execute(window(nso,row),47102628,bytes(obj),(OBJ,0,0),
            extra_registers={"x20":version},stop_before=(47102660,FAIL),
            capture_registers=("x23",),capture_object_reads=True)
        if r["status"]!="reached_boundary" or r["boundary_rva"]!=(47102660 if accepted else FAIL) or after!=bytes(obj):
            raise ValueError("real table lookup boundary")
        if accepted and (r["captured_registers"]["x23"]!=expected or not any(
            x["offset"]==0x1a0+4*(version-BASE) and x["width"]==4 for x in r["object_reads"])):
            raise ValueError("real table value mismatch")
        out.append(dict(version=version,length=expected,accepted=accepted))
    return out

def canon(name):
    if name=="fp":return "x29"
    return "x"+name[1:] if re.fullmatch(r"[wx]\d+",name) else name

def reaching_defs(instructions,root,register):
    """May-reaching definitions on a bounded direct CFG; indirect branches stop."""
    from capstone.arm64 import ARM64_OP_IMM
    bypc={i.address:i for i in instructions}
    states={root:frozenset({-1})};q=deque([root]);steps=0
    while q:
        pc=q.popleft();steps+=1
        if steps>200000:raise ValueError("CFG budget")
        i=bypc[pc];m=i.mnemonic
        _,writes=i.regs_access()
        changed=register in {canon(i.reg_name(r)) for r in writes}
        if m in ("bl","blr") and register in {"x"+str(n) for n in range(19)}:changed=True
        after=frozenset({pc}) if changed else states[pc]
        if m in ("ret","br","eret","brk"):succ=[]
        elif m=="b" or m.startswith("b.") or m in ("cbz","cbnz","tbz","tbnz"):
            target=i.operands[-1].imm if i.operands and i.operands[-1].type==ARM64_OP_IMM else None
            succ=[target] if m=="b" else [target,pc+4]
        else:succ=[pc+4]
        for nxt in succ:
            if nxt not in bypc:continue
            joined=states.get(nxt,frozenset())|after
            if nxt not in states or states[nxt]!=joined:
                states[nxt]=joined;q.append(nxt)
    return states

def source_audit(nso,entries):
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
    rows={w["root"]:w for w in inspect(nso,entries,{r for r,_,_ in SOURCES}|{47146992})}
    result=[]
    for root,read,store in SOURCES:
        row=rows[root];code=window(nso,row)[root];ins=list(md.disasm(code,root))
        ops={i.address:(i.mnemonic,i.op_str) for i in ins}
        if ops.get(read)!=("ldr","w22, [x20, #0x48]") or ops.get(store)!=("str","w22, [x8, #0x84]"):
            raise ValueError("source anchor drift")
        regs={r:reaching_defs(ins,root,r) for r in ("x20","x22","x0")}
        def evidence(reg,at):
            defs=[]
            for pc in sorted(regs[reg].get(at,[])):
                if pc==-1:defs.append(dict(entry_live_in=True));continue
                m,op=ops[pc];rec=dict(site=pc,operation=m,operands=op)
                call=next((c for c in row["calls"] if c["site"]==pc),None)
                if call:rec["call"]=call
                if reg=="x20" and m=="mov" and op=="x20, x0":
                    rec["x0_definitions"]=evidence("x0",pc)
                defs.append(rec)
            return defs
        result.append(dict(root=root,aliases=row["aliases"],load=read,store=store,
            source_object_definitions=evidence("x20",read),index_definitions=evidence("x22",store),
            load_is_unique_reaching_definition=regs["x22"].get(store)==frozenset({read}),
            complete_runtime_provenance_verified=False))
    row=rows[47146992];code=window(nso,row)[row["root"]];ins=list(md.disasm(code,row["root"]))
    defs=reaching_defs(ins,row["root"],"x21").get(47147480,frozenset())
    ops={i.address:(i.mnemonic,i.op_str) for i in ins}
    initial=dict(site=47147480,reaching_definitions=[dict(site=pc,operation=ops[pc][0],operands=ops[pc][1]) for pc in sorted(defs) if pc in ops],
        entry_live_in=-1 in defs,unique_negative_one=defs==frozenset({47147200}) and ops.get(47147200)==("mov","w21, #-1"))
    return dict(index_sources=result,initializer=initial,complete_lifecycle_verified=False)

def main():
    from bdsp_nso_codegen import NSO,load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("binary","identity","modules","output"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();read=lambda p:json.loads(p.read_text())
    raw,_=fetch("metadata");meta=bind(raw);nso=NSO(load(None));nso.dynamic()
    payload=pin(read(a.binary))
    verify,=[r for r in read(a.identity)["windows"] if r["root"]==47102464]
    lookup=native_lookup(nso,verify,payload)
    entries,modules,skipped=cross_image_entries(nso,raw,meta,read(a.modules))
    if skipped or len(modules)!=45:raise ValueError("module coverage")
    result=dict(schema="BDSP.VersionedSaveReference.V1",native_lookup=lookup,
        sources=source_audit(nso,entries),strict_reference=True,actual_save_verified=False,
        full_native_hash_execution_verified=False)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
