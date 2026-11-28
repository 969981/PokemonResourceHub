"""Produce a review queue for SV unresolved icon names; never promote candidates."""
import argparse,csv,json,re,hashlib
from collections import Counter,defaultdict
from pathlib import Path,PurePosixPath
from resourcehub.mapping.native_items import assets
from resourcehub.database.unified import safe_path

def numeric_token(s):
    m=re.fullmatch(r"item_([0-9]+)",s.removesuffix(".bntx"))
    return int(m.group(1)) if m else None

def audit(root,out):
    rows=[json.loads(s) for s in (out/"native-items.jsonl").read_text(encoding="utf-8").splitlines()]
    by,_=assets(root,"SV")
    by_number=defaultdict(list)
    for path,images in by.items():
        n=numeric_token(PurePosixPath(path).name)
        if n is not None:by_number[n].extend(images)
    exact=defaultdict(set)
    for r in rows:
        if r["game"]=="SV" and r["status"]=="static_table_match":
            exact[r["source_path"]].add(r["item_id"])
    queue=[]
    for r in rows:
        if r["game"]!="SV" or r["status"] not in ("candidate_zero_pad","unresolved","ambiguous"):continue
        n=numeric_token(r["icon_name"])
        options=by_number.get(n,[]) if n is not None else []
        checked={}
        for opt in options:
            p=safe_path(root,opt["path"])
            if hashlib.sha256(p.read_bytes()).hexdigest()!=opt["sha256"]:raise ValueError("candidate PNG hash mismatch")
            checked[opt["path"]]={"path":opt["path"],"native_path":opt["source_path"],"sha256":opt["sha256"],"exact_item_ids":sorted(exact[opt["source_path"]]),"texture":opt["texture"]}
        queue.append({"item_id":r["item_id"],"icon_name":r["icon_name"],"record_offset":r["record_offset"],"table_sha256":r["table_sha256"],"status":r["status"],"candidate_count":len(checked),"candidates":list(checked.values()),"runtime_verified":False})
    report={"rows":len(queue),"unique_item_ids":len({r["item_id"] for r in queue}),"status_counts":dict(Counter(r["status"] for r in queue)),"candidate_cardinality":dict(Counter(str(r["candidate_count"]) for r in queue)),"promoted":0,"selector_proof":"pending"}
    with (out/"sv-item-review.jsonl").open("w",encoding="utf-8") as f:
        for r in queue:f.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+"\n")
    with (out/"sv-item-review.csv").open("w",encoding="utf-8-sig",newline="") as f:
        keys=("item_id","icon_name","record_offset","status","candidate_count","runtime_verified","candidates")
        w=csv.DictWriter(f,fieldnames=keys,extrasaction="ignore");w.writeheader()
        for r in queue:w.writerow(dict(r,candidates=json.dumps(r["candidates"],ensure_ascii=False)))
    (out/"sv-item-review-manifest.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    return report
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--assets",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();print(json.dumps(audit(a.assets,a.out),indent=2))
if __name__=="__main__":main()
