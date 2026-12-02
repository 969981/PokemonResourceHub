"""BDSP native movement reference with explicit row-index and RNG boundaries.

No assumption about RandomGroupWork interval or actual table contents.
"""
from dataclasses import dataclass
import argparse
import json
from pathlib import Path

@dataclass(frozen=True)
class ZoneRow:
    zone_id:int
    neighbors:tuple[int,...]

def resolve_zone_id(rows,zone_id):
    """Native setter scans for the first matching zone; no match means no write."""
    return next((i for i,row in enumerate(rows) if row.zone_id==zone_id),None)

def next_row(rows,index,encount,*,branch_roll=None,random_offset=None,neighbor_index=None):
    """Pure reference; caller supplies RNG outputs, not a claimed distribution."""
    n=len(rows)
    if type(index) is not int or not 0<=index<n:raise ValueError("row index outside table")
    if encount!=1:return index
    if type(branch_roll) is not int or not 0<=branch_roll<16:raise ValueError("unsupported synthetic branch roll")
    if branch_roll==0:
        if type(random_offset) is not int or not 1<=random_offset<n:
            raise ValueError("synthetic nonzero cyclic offset outside table")
        return (index+random_offset)%n
    adjacent=rows[index].neighbors
    if type(neighbor_index) is not int or not 0<=neighbor_index<len(adjacent):
        raise ValueError("neighbor index outside table")
    target=resolve_zone_id(rows,adjacent[neighbor_index])
    return index if target is None else target

ANCHORS={
32542464:("625c3c82e057aaeb4e4248c5c0d4e26f5577513e560b786cae638caf3ba57336",{
32542644:("ldr","w8, [x8, #0x10]"),32542648:("cmp","w8, w20"),32542652:("b.eq","#0x1f08fd4"),
32542656:("add","w21, w21, #1"),32542740:("add","x8, x8, x9, lsl #5"),32542744:("str","w21, [x8, #0x20]")}),
32543728:("dd043748a086f4a575f4cca8d0f1e717c90da7d7b239053e4debaff0c6f0608d",{
32543860:("ldrb","w8, [x8, #0x3c]"),32543864:("cmp","w8, #1"),32543916:("mov","w0, #1"),
32543924:("ldr","w1, [x8, #0x18]"),32543992:("ldr","w22, [x8, #0x20]"),
32544012:("ldr","x23, [x8, #0x18]"),32544040:("add","w9, w22, w20"),
32544044:("sdiv","w10, w9, w23"),32544048:("msub","w9, w10, w23, w9"),32544056:("str","w9, [x8, #0x20]")}),
32544704:("c7c64c8bfdad9ecea02f1f13672765e05254020ad3b5ebdccd8e7fea3fcc72c8",{
32544804:("mov","w0, w19"),32544928:("ldrb","w8, [x8, #0x3c]"),32544932:("cmp","w8, #1"),
32544940:("mov","w0, #0x10"),32544952:("cbz","w0, #0x1f09824"),
32545016:("ldrsw","x24, [x8, #0x20]"),32545064:("add","x8, x8, x24, lsl #3"),
32545072:("ldr","w0, [x8, #0x14]"),32545120:("ldr","x8, [x8, #0x18]"),
32545136:("add","x8, x8, w20, sxtw #2"),32545140:("ldr","w1, [x8, #0x20]"),
32545144:("mov","w0, w19")})}
CALLS={32543728:{32543928:26866704},32544704:{32544808:32543728,32544948:26840240,
    32545080:26840240,32545148:32542464}}

def verify_movement(report):
    windows={w["rva"]:w for w in report["windows"]}
    operands=calls=0
    for entry,(digest,anchors) in ANCHORS.items():
        w=windows[entry]
        if w["sha256"]!=digest:raise ValueError("movement window identity drift")
        ops={i["site"]:(i["operation"],i["operands"]) for i in w["operands"]}
        for site,expected in anchors.items():
            if ops.get(site)!=expected:raise ValueError(f"movement operand drift at {site}")
            operands+=1
        seen={r["site"]:r["target"] for r in w["direct_calls"]}
        for site,target in CALLS.get(entry,{}).items():
            if seen.get(site)!=target:raise ValueError(f"movement call drift at {site}")
            calls+=1
    return dict(operand_matches=operands,call_matches=calls,zone_field_is_row_index_static=True,
        movement_reference_only=True,random_interval_verified=False,actual_table_verified=False,
        native_save_serialization_verified=False)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save",type=Path,required=True);a=p.parse_args()
    print(json.dumps(verify_movement(json.loads(a.save.read_text())),sort_keys=True))
