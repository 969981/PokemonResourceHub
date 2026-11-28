"""SV UI candidate selection and native member decoding, not a verified character selector."""
import argparse
import collections
from contextlib import closing
import csv
import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
from pathlib import Path

REVISION="071b960b93558e4207271a645f619da98e0b5953"
CHAR=re.compile(r"(?:^|[_ /.-])(?:npc|chara(?:cter)?s?|trainer(?:s|class)?|trnr|avatar|mugshot|portrait|face(?:icon)?|rival|gymleader)(?:$|[_ /.-]|\d)",re.I)
POKE=re.compile(r"(?:^|[_ /.-])(?:pm\d{3,5}(?:_\d+)*|poke(?:mon)?(?:icon|_icon|_face|_portrait)|pokemon)(?:$|[_ /.-]|\d)",re.I)
CONTEXT=re.compile(r"(?:^|[/_ .-])(?:trainer|chara|npc|profile|pokedex|zukan|portrait)(?:$|[/_ .-]|\d)",re.I)

def split_name(value):
    return re.sub(r"(?<=[a-z])(?=[A-Z])","_",str(value or ""))

def classify(row):
    name=split_name(row.get("name"))
    # Texture name wins over archive context; a mixed signal requires review.
    p,c=bool(POKE.search(name)),bool(CHAR.search(name))
    if p and c:return "ambiguous","texture_name_conflict"
    if p:return "pokemon_candidate","texture_name"
    if c:return "character_candidate","texture_name"
    if CONTEXT.search(split_name(row.get("source_path"))):
        return "context_review","archive_context_only"
    return "unclassified","no_name_evidence"

def key(row):
    return (row["source_path"],tuple(row["member_chain"]),row["ordinal"])

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def write_json(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def read_rows(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]

def make_plan(evidence, out, expected=24054):
    summary=json.loads((evidence/"summary.json").read_text(encoding="utf-8"))
    rows=read_rows(evidence/"textures.jsonl")
    if (not summary["complete"] or summary["actual_sources"]!=953
        or summary["counts"]["discovered_textures"]!=expected or len(rows)!=expected
        or len({key(r) for r in rows})!=len(rows)
        or any(r["status"]!="STRUCTURE_PARSED" for r in rows)):
        raise ValueError("UI audit coverage or identity drift")
    for row in rows:
        row["category"],row["classification_evidence"]=classify(row)
    out.mkdir(parents=True,exist_ok=False)
    write_json(out/"texture-candidates.json",rows)
    counts=dict(collections.Counter(r["category"] for r in rows))
    write_json(out/"selection-summary.json",dict(source_revision=REVISION,source_textures=len(rows),
          source_ledger_sha256=digest(evidence/"textures.jsonl"),counts=counts,
          semantic_identity_status="unresolved",scope="name-based candidate discovery"))
    return rows

def index_db(out, rows):
    with closing(sqlite3.connect(out/"CharacterResourceCandidates.sqlite")) as db, db:
        db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE asset(sha256 TEXT PRIMARY KEY, path TEXT NOT NULL UNIQUE, width INTEGER NOT NULL,height INTEGER NOT NULL);
        CREATE TABLE candidate(source_path TEXT NOT NULL, member_chain TEXT NOT NULL, ordinal INTEGER NOT NULL,
          texture_name TEXT NOT NULL, category TEXT NOT NULL, evidence TEXT NOT NULL,
          sha256 TEXT REFERENCES asset(sha256), status TEXT NOT NULL,
          character_id TEXT, species_id INTEGER, form_id INTEGER, gender TEXT, shiny INTEGER,
          PRIMARY KEY(source_path,member_chain,ordinal));
        CREATE INDEX candidate_name ON candidate(texture_name);
        CREATE INDEX candidate_category ON candidate(category,status);
        """)
        for r in rows:
            sha=r.get("png_sha256")
            if sha:
                db.execute("INSERT OR IGNORE INTO asset VALUES(?,?,?,?)",
                           (sha,r["png"],r["width"],r["height"]))
            db.execute("INSERT INTO candidate VALUES(?,?,?,?,?,?,?,?,NULL,NULL,NULL,NULL,NULL)",
                       (r["source_path"],json.dumps(r["member_chain"]),r["ordinal"],r["name"],r["category"],
                        r["classification_evidence"],sha,r.get("decode_status","not_selected")))
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("SQLite integrity failure")

def run(root,evidence,decoder,out):
    # Pinned upstream reader checks BNTX source hash, identity, CRC and dimensions.
    from scripts.resource_pipeline.SVImageBatchExport import members, decode, local_path
    rows=make_plan(evidence,out)
    selected=[r for r in rows if r["category"] in ("pokemon_candidate","character_candidate")]
    if not selected:raise ValueError("no name-selected textures; inspect plan")
    groups=collections.defaultdict(list)
    for r in selected:groups[(r["source_path"],tuple(r["member_chain"]))].append(r)
    with tempfile.TemporaryDirectory() as temp:
        scratch=Path(temp)
        for (source,chain), wanted in sorted(groups.items()):
            try:
                data=local_path(root,"virtual",source).read_bytes()
                if hashlib.sha256(data).hexdigest().upper()!=wanted[0]["source_sha256"].upper():
                    raise ValueError("source hash mismatch")
                matches=[m for m in members(data) if tuple([*m.get("parent_chain",[]),m["member_index"]])==chain]
                if len(matches)!=1:raise ValueError("member missing or ambiguous")
                m=matches[0]
                for r in wanted:
                    if (m["sha256"]!=r["member_sha256"] or r["ordinal"]>=len(m["textures"])
                        or any(m["textures"][r["ordinal"]][k]!=r[k] for k in ("name","width","height","ordinal"))):
                        raise ValueError("member or texture evidence mismatch")
                dest=scratch/"decoded"
                try:
                    actual=decode(decoder,data,m,dest,scratch)
                    for r in wanted:
                        a=actual[r["ordinal"]]
                        r["decode_status"]=a["status"]
                        if a["status"]!="PNG_STRUCTURE_VERIFIED":
                            r["decode_error"]=a.get("error","decoder did not verify PNG")
                            continue
                        p=dest/a["file"]
                        sha=digest(p)
                        target=out/"png"/(sha+".png")
                        target.parent.mkdir(exist_ok=True)
                        if not target.exists():shutil.copyfile(p,target)
                        if digest(target)!=sha:raise ValueError("PNG content drift")
                        r.update(png=target.relative_to(out).as_posix(),png_sha256=sha)
                finally:
                    if dest.exists():shutil.rmtree(dest)
            except Exception as exc:
                for r in wanted:
                    if not r.get("png_sha256"):
                        r.update(decode_status="failed",decode_error=str(exc))
    index_db(out,rows)
    write_json(out/"texture-candidates.json",rows)
    good=[r for r in selected if r.get("png_sha256")]
    failure=len(selected)-len(good)
    summary=dict(source_revision=REVISION,scanned=len(rows),selected=len(selected),verified_pngs=len(good),
        unique_pngs=len({r["png_sha256"] for r in good}),failed=failure,
        categories=dict(collections.Counter(r["category"] for r in good)),
        identity_status="candidate_only",pixel_equivalence_proven=False)
    write_json(out/"manifest.json",summary)
    print(json.dumps(summary,indent=2))
    return 2 if failure else 0

def main():
    p=argparse.ArgumentParser()
    for arg in ("root","evidence","decoder","out"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    return run(a.root.resolve(),a.evidence.resolve(),a.decoder.resolve(),a.out.resolve())

if __name__=="__main__":raise SystemExit(main())
