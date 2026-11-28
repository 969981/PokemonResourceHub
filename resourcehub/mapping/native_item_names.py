"""Join native message labels to game-scoped Item IDs without promoting image candidates."""
import argparse,csv,hashlib,json,re,sqlite3,subprocess
from collections import Counter
from contextlib import closing
from pathlib import Path
from resourcehub.mapping.native_items import SPECS

ROOTS={
 "ZA":"Unpack/v2.0.2/romfs/arc/data.trpfs/virtual_converted/ik_message/dat",
 "SWSH":"Unpack/v1.3.2/parsed/bin/message",
 "SV":"Unpack/4.0.0/romfs/arc/data.trpfs/virtual_converted/message/dat",
}
LANG={"Simp_Chinese":"zh-Hans","Trad_Chinese":"zh-Hant","JPN":"ja","JPN_KANJI":"ja-Kanji","English":"en","French":"fr","German":"de","Italian":"it","Korean":"ko","Spanish":"es","LATAM":"es-419"}
FIELDS=("game","version","item_id","language","display_name","label","ordinal","label_hash","message_source","label_source","message_sha256","label_sha256","source_revision","status")

def read(p):
    b=p.read_bytes()
    return b,hashlib.sha256(b).hexdigest()

def indexed(rows):
    out={}
    for r in rows:
        i=int(r["index"])
        if i in out:raise ValueError("duplicate message index")
        out[i]=r
    return out

def id_from_label(label):
    m=re.fullmatch(r"ITEMNAME_([0-9]+)",label)
    return int(m.group(1)) if m else None

def entries(game,root):
    if game=="SV":
        for lang in LANG:
            base=root/ROOTS[game]/lang/"common"
            p,q=base/"itemname.messages.csv",base/"itemname.labels.csv"
            if not p.exists() and not q.exists():continue
            b,bh=read(p);c,ch=read(q)
            labels={}
            for r in csv.DictReader(c.decode("utf-8-sig").splitlines()):
                i=int(r["ordinal"])
                if i in labels:raise ValueError("duplicate SV label ordinal")
                labels[i]=(r["label"],r["hash64"])
            for r in csv.DictReader(b.decode("utf-8-sig").splitlines()):
                if r["text_status"]!="DECODED":continue
                i=int(r["ordinal"])
                if labels.get(i)!=(r["label"],r["hash64"]):raise ValueError("SV label crosscheck")
                yield (lang,r["label"],i,r["hash64"],r["text"],p.relative_to(root).as_posix(),q.relative_to(root).as_posix(),bh,ch)
        return
    for lang in LANG:
        base=root/ROOTS[game]/lang/"common"
        p,q=base/"itemname.dat.json",base/"itemname.tbl.json"
        if not p.exists() and not q.exists():continue
        b,bh=read(p);c,ch=read(q);dat,tbl=json.loads(b),json.loads(c)
        msg=indexed(dat["messages"] if game=="ZA" else dat)
        labels=indexed(tbl["entries"] if game=="ZA" else tbl)
        for i,r in labels.items():
            if i not in msg:continue
            text=msg[i]["displayText" if game=="ZA" else "text"]
            yield (lang,r["name"],i,r["hash"],text,p.relative_to(root).as_posix(),q.relative_to(root).as_posix(),bh,ch)

def build(upstream,out):
    rows=[];seen=set();summary={}
    with closing(sqlite3.connect(out/"native-items.sqlite")) as db,db:
        for game,(version,rev,_,_) in SPECS.items():
            root=upstream/game
            actual=subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
            if actual!=rev:raise ValueError("upstream revision mismatch "+game)
            ids={r[0] for r in db.execute("SELECT DISTINCT item_id FROM native_item_image WHERE game=? AND placeholder=0",(game,))}
            counts=Counter()
            for lang,label,i,h,text,p,q,ph,qh in entries(game,root):
                item=id_from_label(label)
                if item not in ids or lang not in LANG or not isinstance(text,str) or not text.strip():continue
                key=(game,item,LANG[lang])
                if key in seen:raise ValueError("duplicate item language "+str(key))
                seen.add(key);counts[LANG[lang]]+=1
                rows.append((game,version,item,LANG[lang],text,label,i,h,p,q,ph,qh,rev,"static_label_match"))
            for lang in ("zh-Hans","zh-Hant","ja","en"):
                if not counts[lang]:raise ValueError("required language missing "+game+" "+lang)
            summary[game]={"eligible_items":len(ids),"language_counts":dict(counts),"missing_by_language":{k:len(ids)-v for k,v in counts.items()}}
        db.execute("CREATE TABLE native_item_name ("+",".join(k+(" INTEGER" if k in ("item_id","ordinal") else " TEXT NOT NULL") for k in FIELDS)+", PRIMARY KEY(game,version,item_id,language))")
        db.executemany("INSERT INTO native_item_name VALUES ("+",".join("?" for _ in FIELDS)+")",rows)
        db.execute("CREATE INDEX native_item_name_search ON native_item_name(game,language,display_name)")
        db.execute("CREATE VIEW native_item_image_localized AS SELECT i.*, n.language,n.display_name,n.label AS name_label,n.status AS name_status FROM native_item_image i LEFT JOIN native_item_name n ON i.game=n.game AND i.version=n.version AND i.item_id=n.item_id")
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("SQLite integrity")
    with (out/"native-item-names.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f);w.writerow(FIELDS);w.writerows(rows)
    with (out/"native-item-names.jsonl").open("w",encoding="utf-8") as f:
        for r in rows:f.write(json.dumps(dict(zip(FIELDS,r)),ensure_ascii=False)+"\n")
    report={"status":"static_label_match_not_runtime_proof","sources":summary,"name_rows":len(rows)}
    (out/"native-item-names-manifest.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--upstream",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();print(json.dumps(build(a.upstream,a.out),indent=2))
if __name__=="__main__":main()
