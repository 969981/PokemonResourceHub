"""Conservative reachable CFG of already decoded native windows; no semantic inference."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

COND={"cbz","cbnz","tbz","tbnz"}
def graph(window):
    ins={i["rva"]:i for i in window["instructions"]}
    start=window["rva"]
    seen=set()
    todo=[start]
    edges=[]
    exits=[]
    while todo:
        pc=todo.pop()
        if pc in seen:
            continue
        seen.add(pc)
        i=ins[pc]
        m=i["mnemonic"]
        op=i["operands"]
        if m in ("ret","br","eret","brk"):
            exits.append(dict(site=pc,kind=m))
            continue
        if m=="b" or m.startswith("b.") or m in COND:
            match=re.search(r"#(0x[0-9a-fA-F]+|-?[0-9]+)$",op)
            if not match:
                exits.append(dict(site=pc,kind="unresolved_branch"))
                continue
            targets=[int(match.group(1),0)]
            if m!="b":
                targets.append(pc+4)
        else:
            targets=[pc+4]
        for target in targets:
            if target in ins:
                edges.append((pc,target))
                todo.append(target)
            else:
                exits.append(dict(site=pc,kind="outside_window",target=target))
    return dict(name=window["name"],rva=start,reachable_instructions=len(seen),decoded_instructions=len(ins),
        internal_edges=len(edges),exit_kinds=dict(Counter(x["kind"] for x in exits)),
        reachable_direct_calls=[c for c in window["direct_calls"] if c["site"] in seen],
        boundary_verified=False,indirect_flow_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    a=p.parse_args()
    data=json.loads(a.input.read_text(encoding="utf-8"))
    rows=[graph(w) for w in data["windows"]]
    print(json.dumps(dict(windows=rows,complete_function_proof=False),sort_keys=True),flush=True)
if __name__=="__main__":
    main()
