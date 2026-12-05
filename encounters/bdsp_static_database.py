"""Lossless specialist SQLite projections for native BDSP mvpoke and legendpoke."""
import argparse
import json
from pathlib import Path
import sqlite3

SCHEMA="""
CREATE TABLE native_row(
 edition TEXT NOT NULL CHECK(edition IN ('bd','sp')),
 sheet TEXT NOT NULL CHECK(sheet IN ('mvpoke','legendpoke')),
 ordinal INTEGER NOT NULL,
 hub_row_id INTEGER NOT NULL UNIQUE,
 source_id INTEGER NOT NULL,
 path_id TEXT NOT NULL,
 source_git_blob TEXT NOT NULL,
 raw_json TEXT NOT NULL CHECK(json_valid(raw_json)),
 PRIMARY KEY(edition,sheet,ordinal));
CREATE TABLE roaming(
 edition TEXT NOT NULL,sheet TEXT NOT NULL DEFAULT 'mvpoke' CHECK(sheet='mvpoke'),
 ordinal INTEGER NOT NULL,zone_id INTEGER NOT NULL,next_count INTEGER NOT NULL,
 PRIMARY KEY(edition,ordinal),FOREIGN KEY(edition,sheet,ordinal) REFERENCES native_row);
CREATE TABLE roaming_candidate(
 edition TEXT NOT NULL,ordinal INTEGER NOT NULL,slot INTEGER NOT NULL,zone_id INTEGER NOT NULL,
 PRIMARY KEY(edition,ordinal,slot),FOREIGN KEY(edition,ordinal) REFERENCES roaming);
CREATE TABLE legendary(
 edition TEXT NOT NULL,sheet TEXT NOT NULL DEFAULT 'legendpoke' CHECK(sheet='legendpoke'),ordinal INTEGER NOT NULL,
 species INTEGER NOT NULL,form INTEGER NOT NULL,waza1 INTEGER NOT NULL,waza2 INTEGER NOT NULL,
 waza3 INTEGER NOT NULL,waza4 INTEGER NOT NULL,bgm_event TEXT NOT NULL,battle_bg INTEGER NOT NULL,
 enc_seq TEXT NOT NULL,setup_effect INTEGER NOT NULL,fixed_bgm INTEGER NOT NULL,fixed_bg INTEGER NOT NULL,
 fixed_seq INTEGER NOT NULL,fixed_effect INTEGER NOT NULL,
 PRIMARY KEY(edition,ordinal),FOREIGN KEY(edition,sheet,ordinal) REFERENCES native_row);
"""
LEG=("monsNo","formNo","waza1","waza2","waza3","waza4","bgmEvent","btlBg","encSeq","setupEffect","isFixedBGM","isFixedBtlBg","isFixedEncSeq","isFixedSetupEffect")
def build(hub,doc,out):
    out.executescript(SCHEMA)
    out.execute("PRAGMA foreign_keys=ON")
    results={}
    for edition,suffix in (("bd","d"),("sp","p")):
        target=doc["targets"]["FieldEncountTable_"+suffix]
        if target["status"]!="fully_decoded":
            raise ValueError("source decode incomplete")
        for sheet,count in (("mvpoke",29),("legendpoke",37)):
            rows=hub.execute("""SELECT r.id,r.source_index,r.properties_json,o.source_id,o.path_id,s.git_blob
                FROM bdsp_native_sheet_row r JOIN bdsp_native_object o ON o.id=r.object_id
                JOIN source s ON s.id=o.source_id
                WHERE o.name=? AND o.edition=? AND r.sheet=? AND s.layer='native' AND s.game='BDSP'
                ORDER BY r.source_index""",("FieldEncountTable_"+suffix,edition,sheet)).fetchall()
            source=target["data"][sheet]
            if len(rows)!=count or len(source)!=count:
                raise ValueError("native sheet coverage mismatch")
            for n,(rid,idx,raw,sid,pid,blob) in enumerate(rows):
                r=json.loads(raw)
                if idx!=n or r!=source[n] or str(pid)!=str(target["path_id"]) or blob!=doc["source"]["git_blob"]:
                    raise ValueError("native row provenance mismatch")
                out.execute("INSERT INTO native_row VALUES (?,?,?,?,?,?,?,?)",(edition,sheet,n,rid,sid,pid,blob,raw))
                if sheet=="mvpoke":
                    if set(r)!={"zoneID","nextCount","nextZoneID"} or len(r["nextZoneID"])!=5:
                        raise ValueError("roaming record layout mismatch")
                    out.execute("INSERT INTO roaming(edition,ordinal,zone_id,next_count) VALUES (?,?,?,?)",(edition,n,r["zoneID"],r["nextCount"]))
                    out.executemany("INSERT INTO roaming_candidate VALUES (?,?,?,?)",((edition,n,i,z) for i,z in enumerate(r["nextZoneID"])))
                else:
                    if set(r)!=set(LEG):
                        raise ValueError("legendary record layout mismatch")
                    out.execute("INSERT INTO legendary VALUES ("+",".join("?" for _ in range(17))+")",(edition,sheet,n,*(r[k] for k in LEG)))
            results[edition+"_"+sheet]=count
    # Replay all projected rows against the raw native source, including unused candidate slots.
    for e,n,z,c,raw in out.execute("SELECT r.edition,r.ordinal,r.zone_id,r.next_count,n.raw_json FROM roaming r JOIN native_row n USING(edition,sheet,ordinal)"):
        edges=[x[0] for x in out.execute("SELECT zone_id FROM roaming_candidate WHERE edition=? AND ordinal=? ORDER BY slot",(e,n))]
        if dict(zoneID=z,nextCount=c,nextZoneID=edges)!=json.loads(raw):
            raise ValueError("roaming replay mismatch")
    for row in out.execute("SELECT l.*,n.raw_json FROM legendary l JOIN native_row n USING(edition,sheet,ordinal)"):
        if dict(zip(LEG,row[3:-1]))!=json.loads(row[-1]):
            raise ValueError("legendary replay mismatch")
    for table,count in (("native_row",132),("roaming",58),("roaming_candidate",290),("legendary",74)):
        if out.execute("SELECT count(*) FROM "+table).fetchone()[0]!=count:
            raise ValueError("projection coverage mismatch")
    if out.execute("PRAGMA integrity_check").fetchall()!=[("ok",)] or out.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("projection integrity failure")
    out.commit()
    return dict(counts=results,raw_rows=132,roaming_candidate_slots=290,lossless_replay=True,runtime_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    out=a.output.resolve()
    hub=Path(__file__).resolve().parent.parent
    if out.exists() or hub in (out,*out.parents):
        raise ValueError("new output must be outside Hub")
    with sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True) as src,sqlite3.connect(out) as dst:
        result=build(src,json.loads(a.input.read_text(encoding="utf-8")),dst)
    print(json.dumps(result,sort_keys=True),flush=True)

if __name__=="__main__":
    main()
