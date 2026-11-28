"""SV item-table business-field audit; no selector or placeholder promotion."""
import argparse,csv,hashlib,json
from collections import Counter,defaultdict
from pathlib import Path
from resourcehub.mapping.native_items import Flat,SPECS,git_blob

# ItemDataArray.fbs, pinned SV revision. Only int32 fields are read here.
FIELDS={"item_type":1,"price":3,"bp":4,"sort_num":13,"item_group":14,"group_id":15,"field_pocket":16,"field_function_type":17,"slot_max_num":24}

def read_rows(raw):
    f=Flat(raw);rows=[];seen=set()
    for t in f.tables():
        def value(k):
            p=f.field(t,k)
            return f.i32(p) if p is not None else 0
        item_id=value(0)
        if item_id<0 or item_id in seen:raise ValueError("duplicate or negative ID")
        seen.add(item_id)
        p=f.field(t,2)
        if p is None:raise ValueError("missing IconName")
        rows.append({"item_id":item_id,"icon_name":f.string(p),"record_offset":t,
                     **{name:value(slot) for name,slot in FIELDS.items()},
                     "present_fields":[name for name,slot in FIELDS.items() if f.field(t,slot) is not None]})
    return rows

def run(upstream,out):
    version,revision,table,oid=SPECS["SV"];raw=(upstream/table).read_bytes()
    if git_blob(raw)!=oid:raise ValueError("native table blob mismatch")
    rows=read_rows(raw);by_id={r["item_id"]:r for r in rows}
    def read_jsonl(name):
        return [json.loads(l) for l in (out/name).read_text(encoding="utf-8").splitlines()]
    images=[r for r in read_jsonl("native-items.jsonl") if r["game"]=="SV"]
    names=defaultdict(dict)
    for n in read_jsonl("native-item-names.jsonl"):
        if n["game"]=="SV":names[n["item_id"]][n["language"]]=n["display_name"]
    by_status=defaultdict(set)
    for r in images:
        source=by_id[r["item_id"]]
        if (source["icon_name"],source["record_offset"])!=(r["icon_name"],r["record_offset"]):raise ValueError("mapping table identity mismatch")
        by_status[r["item_id"]].add(r["status"])
    if set(by_status)!=set(by_id):raise ValueError("incomplete mapping IDs")
    for row in rows:
        i=row["item_id"]
        row.update(mapping_statuses=sorted(by_status[i]),names=names[i],table_sha256=hashlib.sha256(raw).hexdigest(),
                   dummy_named=row["icon_name"]=="item_dummy",runtime_verified=False)
    dummy=[r for r in rows if r["dummy_named"]]
    groups=Counter((r["item_type"],r["field_pocket"]) for r in dummy)
    report={"game":"SV","version":version,"source_revision":revision,"table_git_blob":oid,
            "table_sha256":hashlib.sha256(raw).hexdigest(),"rows":len(rows),
            "dummy_ids":[r["item_id"] for r in dummy],
            "dummy_groups":[{"item_type":k[0],"field_pocket":k[1],"count":v} for k,v in sorted(groups.items())],
            "missing_name_ids":[r["item_id"] for r in rows if not r["names"]],
            "comparison_328_1230":[by_id[i] for i in (328,1230)],"promoted":0}
    with (out/"sv-item-business-fields.jsonl").open("w",encoding="utf-8") as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+"\n")
    (out/"sv-item-business-summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--upstream",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.upstream,a.out)
if __name__=="__main__":main()
