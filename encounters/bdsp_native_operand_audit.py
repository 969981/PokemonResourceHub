"""Inspect native roaming parameter evidence without claiming full dataflow."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import struct

FOCUS={"EvCmdAddMovePoke","MovePoke_NextZone","CheckMovePokeEnc","SetMovePokeData","FukkatuMvPoke","SetEncountPokeLv"}
CALLS={"GetWork","CreateSimpleParty","SetMovePokeData","SetMovePokeData_Status","MovePoke_RandomZone","RandomValue","RandomRange","get_Item","SetMovePokeData_ZoneID"}
IMM=re.compile(r"^(w[0-7]|x[0-7]),\s*#(-?0x[0-9a-f]+|-?\d+)$",re.I)
def immediate(s):
    m=IMM.fullmatch(s)
    if not m:
        return None
    return m[1],int(m[2],0)

def audit(data):
    result=[]
    for w in data["windows"]:
        if w["name"] not in FOCUS:
            continue
        ins=w["instructions"]
        starts={w["rva"]}
        # Recognize direct branch destinations and the instruction after each branch/call.
        for i in ins:
            m=i["mnemonic"]
            if m in ("b","bl","br","blr","ret","cbz","cbnz","tbz","tbnz") or m.startswith("b."):
                starts.add(i["rva"]+4)
                if m!="bl":
                    target=re.search(r"#(0x[0-9a-fA-F]+|-?\d+)$",i["operands"])
                    if target:
                        starts.add(int(target[1],0))
        calls={c["site"]:c for c in w["direct_calls"]}
        # Only immediate MOV assignments in the same straight-line block.
        # Any other use of a register as first operand invalidates its candidate.
        constants={}
        found=[]
        conversions=Counter()
        conversion_sites=[]
        for i in ins:
            pc,m,op=i["rva"],i["mnemonic"],i["operands"]
            if pc in starts:
                constants.clear()
            if m in ("fmov","fcvtzs","fcvtzu","scvtf","ucvtf","fcvt","fcmp"):
                conversions[m]+=1
                conversion_sites.append(dict(site=pc,operation=m))
            if pc in calls:
                c=calls[pc]
                aliases=[x["type_name"]+"."+x["name"] for x in c["aliases"]]
                if any(x["name"] in CALLS for x in c["aliases"]):
                    found.append(dict(site=pc,target=c["target"],aliases=aliases,
                        immediate_candidates=dict(constants),same_block_only=True))
                constants.clear()
                continue
            # Conservative: only keep adjacent simple assignments and known non-writes.
            # Unknown instructions clear candidates; avoids false propagation.
            v=immediate(op) if m in ("mov","movz") else None
            if v:
                r,value=v
                canonical="x"+r[1:]
                constants[canonical]=dict(register=r,value=value,site=pc)
            elif m not in ("nop",):
                constants.clear()
        result.append(dict(method=w["name"],rva=w["rva"],floating_ops=dict(conversions),
            conversion_sites=conversion_sites,calls=found,full_dataflow_verified=False))
    if len(result)!=6:
        raise ValueError("focus window coverage")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    a=p.parse_args()
    result=audit(json.loads(a.input.read_text(encoding="utf-8")))
    print(json.dumps(dict(native_operand_audit=result,full_dataflow_verified=False),sort_keys=True),flush=True)
if __name__=="__main__":
    main()
