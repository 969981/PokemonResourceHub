"""Validate independent compiled upstream SpriteName outputs and import Personal facts."""
import argparse
import csv
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from resourcehub.mapping.pkhex_sprite import sprite_key

def validate(probe, output):
    probe, output = Path(probe), Path(output)
    summary = json.loads((probe/"probe_summary.json").read_text(encoding="utf-8"))
    counts = Counter()
    examples = []
    with (probe/"sprite_vectors.jsonl").open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            # Direct SpriteName does NOT perform SpriteBuilder's version-dependent rewrites.
            actual = sprite_key(r["species"],r["form"],r["gender"],r["argument"],
                                context=r["context"],shiny=r["shiny"],allow_shiny=r["allow"],
                                style="b",builder_normalization=False)[1:]
            counts["vectors"] += 1
            if actual != r["key"]:
                counts["mismatches"] += 1
                if len(examples) < 20:
                    examples.append(dict(r,python=actual))
    if counts["vectors"] != summary["vector_count"] or not counts["vectors"]:
        raise ValueError("missing parity vectors")
    report = {"vectors":counts["vectors"],"mismatches":counts["mismatches"],
              "examples":examples,"personal_tables":summary["tables"]}
    (output/"parity_summary.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    if counts["mismatches"]:
        raise ValueError(f"SpriteName parity failed: {counts['mismatches']}")
    # Personal tables use upstream PKHeX values; no assertion that they are raw game IDs.
    with closing(sqlite3.connect(output/"pkhex_resources.sqlite")) as db, db:
        for name, keys, primary in [
            ("personal_entries",("table","index","record_type","hp","atk","def","spe","spa","spd","type1","type2","gender_ratio","form_count","form_stats_index","catch_rate","growth","ability_count","abilities"),("table","index")),
            ("personal_forms",("table","species","form","personal_index","present_in_game","has_separate_stats"),("table","species","form"))]:
            rows = [json.loads(x) for x in (probe/(name+".jsonl")).read_text(encoding="utf-8").splitlines()]
            for r in rows:
                for k in keys:
                    if isinstance(r[k],list): r[k] = json.dumps(r[k],separators=(",",":"))
                    elif isinstance(r[k],bool): r[k] = int(r[k])
            columns = ",".join('"'+k+'"' for k in keys)
            pk = ",".join('"'+k+'"' for k in primary)
            db.execute("CREATE TABLE pkhex_"+name+" ("+columns+", PRIMARY KEY("+pk+"))")
            db.executemany("INSERT INTO pkhex_"+name+" VALUES ("+",".join("?" for _ in keys)+")",
                           [tuple(r[k] for k in keys) for r in rows])
            expected = sum(t["entries" if name=="personal_entries" else "forms"] for t in summary["tables"].values())
            if len(rows)!=expected: raise ValueError("Personal count mismatch")
            with (output/"csv"/(name+".csv")).open("w",encoding="utf-8",newline="") as f:
                w=csv.DictWriter(f,fieldnames=keys); w.writeheader(); w.writerows(rows)
            (output/"json"/(name+".json")).write_text(json.dumps(rows,indent=2)+"\n",encoding="utf-8")
        if db.execute('SELECT COUNT(*) FROM pkhex_personal_forms f LEFT JOIN pkhex_personal_entries e ON f."table"=e."table" AND f.personal_index=e."index" WHERE e."index" IS NULL').fetchone()[0]:
            raise ValueError("orphan Personal form mapping")
    manifest_path=output/"manifest.json"
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["tables"].update({name:sum(t[key] for t in summary["tables"].values()) for name,key in [("personal_entries","entries"),("personal_forms","forms")]})
    manifest["sprite_name_parity"]={"vectors":counts["vectors"],"mismatches":0}
    manifest_path.write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--probe",required=True)
    p.add_argument("--output",required=True)
    args=p.parse_args()
    validate(args.probe,args.output)
