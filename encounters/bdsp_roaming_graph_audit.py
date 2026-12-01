"""Audit raw roaming adjacency candidate interpretation; no runtime probability claim."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3

def audit(doc):
    report={}
    data={}
    for e,s in (("bd","d"),("sp","p")):
        rows=doc["targets"]["FieldEncountTable_"+s]["data"]["mvpoke"]
        if len(rows)!=29 or any(len(r["nextZoneID"])!=5 for r in rows):
            raise ValueError("roaming layout mismatch")
        zones={r["zoneID"] for r in rows}
        counts=Counter(r["nextCount"] for r in rows)
        # Treat prefix rule as a candidate, preserve all slots and report discrepancies.
        invalid=[r["zoneID"] for r in rows if not 0<=r["nextCount"]<=5]
        edges=[(r["zoneID"],i,z) for r in rows if 0<=r["nextCount"]<=5 for i,z in enumerate(r["nextZoneID"][:r["nextCount"]])]
        tail=[z for r in rows if 0<=r["nextCount"]<=5 for z in r["nextZoneID"][r["nextCount"]:]]
        links={(a,b) for a,i,b in edges}
        report[e]=dict(rows=len(rows),unique_zones=len(zones),next_count_histogram=dict(counts),
            prefix_slots=len(edges),unique_prefix_links=len(links),nonlocal_prefix_slots=sum(b not in zones for a,i,b in edges),
            self_links=sum(a==b for a,i,b in edges),nonreciprocal_links=sum((b,a) not in links for a,b in links),
            tail_histogram=dict(Counter(tail)),invalid_counts=invalid)
        data[e]=rows
    return dict(editions=report,editions_identical=data["bd"]==data["sp"],prefix_rule_runtime_verified=False,probabilities_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(audit(json.loads(a.input.read_text(encoding="utf-8"))),sort_keys=True),flush=True)
if __name__=="__main__":
    main()
