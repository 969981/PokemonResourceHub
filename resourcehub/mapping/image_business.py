"""Read-only source-scoped Pokemon/item image index and optional named copies."""
import argparse
import csv
import hashlib
import json
import re
import shutil
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path, PurePosixPath
from resourcehub.database.unified import safe_path

VERIFIED = {"verified", "verified_crosswalk", "upstream_static_selector"}
ITEM = re.compile(r"(?<![a-z0-9])(?:item|itemicon|icon_item)[_-]?(\d{1,5})(?!\d)", re.I)
POKE = re.compile(r"(?<![a-z0-9])(?:poke_capture|poke_icon|pokeicon_[sl]|pm)[_-]?(\d{4})(?:[_-](\d{2,3}))?", re.I)
SPRITE = re.compile(r"([abc])_(\d+)(?:[_-].*)?$", re.I)
HASH = re.compile(r"(?:\d+x\d+_)?[0-9a-f]{16,}", re.I)

def clean(s):
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", str(s)).strip("_").lower()[:100] or "unknown"

def obj(v):
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return {}
    return v if isinstance(v, dict) else {}

def names(r):
    m = obj(r.get("metadata"))
    values = []
    for d in (m, obj(m.get("metadata")), obj(m.get("native_evidence"))):
        for k in ("name","texture_name","object_name","raw_name","native_member","source_path",
                  "source","blob","asset_id","stem","key"):
            if isinstance(d.get(k),str) and d[k]:
                values.append(d[k])
    values.extend((r.get("business_key",""),r["source_path"]))
    return list(dict.fromkeys(v for v in values if isinstance(v,str) and v))

def classify(r):
    ns,kind,key,variant = (r.get(k,"") for k in ("namespace","kind","business_key","variant"))
    game,cat,use = r["source_id"],r["category"].lower(),r["usage"]
    valid = r["file_status"] != "quarantined_dimension"
    verified = valid and r.get("mapping_status") in VERIFIED
    if verified and ns=="HOME.PokemonSelector" and kind=="pokemon" and variant in ("portrait","box_icon"):
        return ("pokemon",variant,ns,key,variant,"verified_native_selector",PurePosixPath(r["source_path"]).stem)
    if verified and ns=="PKHeX.ModernItemIndex" and kind=="item" and key.isdecimal():
        return ("item","icon",ns,key,variant,"verified_business_id","item_"+key.zfill(4))
    if verified and ns=="HOME.BallItemID" and kind=="item" and key.isdecimal():
        return ("item","ball_item_icon",ns,key,variant,"verified_native_selector","item_"+key.zfill(4))
    if game=="PKHEX" and ns.startswith("ResX:") and SPRITE.fullmatch(key):
        use={"a":"artwork","b":"classic_sprite","c":"circular_sprite"}[key[0].lower()]
        return ("pokemon",use,ns,key,"","verified_resource_key" if verified else "candidate",key)
    if valid and kind=="item" and ns in ("SWSH.NativeItemID","LGPE.ItemResourceCandidate") and key.isdecimal():
        return ("item","icon_candidate",ns,key,variant,"candidate","item_"+key.zfill(4))
    paths=names(r)
    item=cat in ("item","items") or kind=="item"
    poke=cat in ("pokemon","portrait","box_icon","pokemon_icons") or kind=="pokemon"
    if not item and not poke and game=="BDSP":
        item=any(ITEM.search(p) for p in paths)
        poke=not item and any(POKE.search(p) for p in paths)
    if not (item or poke):
        return None
    for p in paths:
        m=(ITEM if item else POKE).search(p)
        if not m:
            continue
        token=m[0]+re.match(r"[a-zA-Z0-9_-]*",p[m.end():])[0]
        usage="icon_candidate" if item else "usage_unresolved"
        if not item:
            if game=="LA" and token.lower().startswith("pokeicon_s_"):
                usage="box_icon_candidate"
            elif game=="LA" and token.lower().startswith("pokeicon_l_"):
                usage="large_icon_candidate"
            elif game=="HOME" and use in ("portrait","box_icon"):
                usage=use
            elif game=="SWSH" and token.lower().startswith("poke_icon_"):
                usage="box_icon_candidate"
            elif game=="LGPE" and use=="box_icon":
                usage="box_icon_candidate"
        return ("item" if item else "pokemon",usage,game+".NativeNameToken",token,"",
                "candidate" if valid else "quarantined",token)
    label="unresolved"
    for p in paths:
        stem=PurePosixPath(p).stem
        if len(stem)>2 and re.search(r"[a-zA-Z]",stem) and not HASH.fullmatch(stem) and not stem.isdecimal() and not stem.startswith(("[","{")):
            label=stem
            break
    return ("item" if item else "pokemon","usage_unresolved",game+".ArchivePath",r["source_path"],"",
            "unresolved" if valid else "quarantined",label)

def tokens(kind,ns,key,label):
    """Structured raw tokens are searchable; no implicit canonical crosswalk."""
    result=dict(species_token=None,form_token=None,gender_token=None,shiny_token=None,
                native_item_token=None,verified_item_id=None)
    if kind=="item":
        if ns=="PKHeX.ModernItemIndex" and key.isdecimal():
            result["verified_item_id"]=int(key)
        if ns in ("PKHeX.ModernItemIndex","HOME.BallItemID","SWSH.NativeItemID","LGPE.ItemResourceCandidate") and key.isdecimal():
            result["native_item_token"]=int(key)
        else:
            m=ITEM.search(label)
            if m:
                result["native_item_token"]=int(m[1])
    else:
        m=POKE.search(label)
        if m:
            result["species_token"]=int(m[1])
            if m[2] is not None:
                result["form_token"]=int(m[2])
        if ns=="HOME.PokemonSelector":
            m=re.fullmatch(r"poke_(?:capture|icon)_(\d{4})_(\d{3})_([a-z]{2})_.*_([nr])",label,re.I)
            if m:
                result.update(gender_token=m[3],shiny_token=m[4])
        elif ns.startswith("ResX:") and SPRITE.fullmatch(key):
            result["species_token"]=int(SPRITE.fullmatch(key)[2])
    return result

def read_names(folder):
    if folder is None:
        return {}
    return {locale:(folder/("text_Items_"+locale+".txt")).read_text(encoding="utf-8-sig").splitlines()
            for locale in ("en","zh-Hans","zh-Hant","ja")}

def records(db,item_names):
    db.row_factory=sqlite3.Row
    query="""SELECT f.id,f.source_id,s.version,s.revision,f.relative_path,f.source_path,
                    f.category,f.usage,f.status AS file_status,f.sha256,a.width,a.height,
                    l.namespace,l.kind,l.business_key,l.variant,l.status AS mapping_status,l.evidence,l.metadata
             FROM asset_file f JOIN catalog_source s ON s.id=f.source_id
             JOIN content_asset a ON a.sha256=f.sha256 LEFT JOIN resource_lookup l ON l.file_id=f.id
             ORDER BY f.id,l.namespace,l.business_key,l.variant"""
    groups=defaultdict(list)
    for row in db.execute(query):
        r={k:v if v is not None else "" for k,v in dict(row).items()}
        groups[r["id"]].append(r)
    out=[]
    for group in groups.values():
        found={}
        for r in group:
            c=classify(r)
            if c is not None:
                found.setdefault(c[:6],(c,r))
        if any(c[5] not in ("unresolved","quarantined") for c,r in found.values()):
            found={k:v for k,v in found.items() if v[0][5] not in ("unresolved","quarantined")}
        for c,r in found.values():
            kind,usage,ns,key,variant,status,label=c
            localized={}
            if ns=="PKHeX.ModernItemIndex" and status=="verified_business_id":
                i=int(key)
                localized={locale:strings[i] for locale,strings in item_names.items() if i<len(strings) and strings[i]}
                if "en" in localized:
                    label+="_"+localized["en"]
            identity=json.dumps([r["relative_path"],ns,key,variant,usage,status],ensure_ascii=False)
            suffix=hashlib.sha256(identity.encode()).hexdigest()[:16]
            ext=PurePosixPath(r["relative_path"]).suffix.lower()
            alias="/".join((clean(r["source_id"]),clean(r["version"]),kind,usage,clean(label)+"__"+suffix+ext))
            out.append(dict(source=r["source_id"],version=r["version"],source_revision=r["revision"],
                            kind=kind,usage=usage,namespace=ns,business_key=key,variant=variant,status=status,
                            source_mapping_status=r["mapping_status"],file_status=r["file_status"],
                            **tokens(kind,ns,key,label),
                            source_path=r["source_path"],original_path=r["relative_path"],named_path=alias,
                            sha256=r["sha256"],width=r["width"],height=r["height"],native_names=names(r),
                            localized_names=localized,evidence=r["evidence"],source_metadata=obj(r["metadata"])))
    out.sort(key=lambda r:r["named_path"])
    if len({r["named_path"] for r in out})!=len(out):
        raise ValueError("named path collision")
    return out

def export(database,out,*,item_names=None,assets=None):
    out=Path(out).resolve()
    if assets is not None:
        assets=Path(assets).resolve()
        if assets==out or assets in out.parents:
            raise ValueError("output must be outside image-assets")
    out.mkdir(parents=True,exist_ok=False)
    with closing(sqlite3.connect(Path(database).resolve().as_uri()+"?mode=ro",uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0]!=2:
            raise ValueError("expected unified V2 catalog")
        meta=dict(db.execute("SELECT key,value FROM catalog_meta"))
        rows=records(db,read_names(item_names))
    if not rows:
        raise ValueError("no Pokemon or item images")
    fields=list(rows[0])
    def values(r):
        return [json.dumps(r[k],ensure_ascii=False) if isinstance(r[k],(list,dict)) else r[k] for k in fields]
    with (out/"image-mappings.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(fields)
        w.writerows(values(r) for r in rows)
    with (out/"image-mappings.jsonl").open("w",encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+"\n")
    with closing(sqlite3.connect(out/"image-mappings.sqlite")) as db,db:
        db.execute("CREATE TABLE image_mapping ("+",".join(k+(" INTEGER" if k in ("width","height","species_token","form_token","native_item_token","verified_item_id") else " TEXT") for k in fields)+",PRIMARY KEY(named_path))")
        db.executemany("INSERT INTO image_mapping VALUES ("+",".join("?" for _ in fields)+")",(values(r) for r in rows))
        db.execute("CREATE INDEX business_lookup ON image_mapping(source,namespace,business_key,variant,usage,status)")
        db.execute("CREATE INDEX pokemon_tokens ON image_mapping(source,species_token,form_token,usage,status)")
        db.execute("CREATE INDEX item_tokens ON image_mapping(source,native_item_token,verified_item_id,status)")
        db.execute("CREATE INDEX original_lookup ON image_mapping(original_path)")
        db.execute("CREATE INDEX content_lookup ON image_mapping(sha256)")
        db.execute("CREATE TABLE catalog_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
        db.executemany("INSERT INTO catalog_meta VALUES (?,?)",sorted(meta.items()))
    summary={}
    for source in sorted({r["source"] for r in rows}):
        rs=[r for r in rows if r["source"]==source]
        summary[source]=dict(files=len({r["original_path"] for r in rs}),aliases=len(rs),
                             status=dict(Counter(r["status"] for r in rs)),usage=dict(Counter(r["usage"] for r in rs)))
    pk=defaultdict(set)
    for r in rows:
        if r["namespace"]=="PKHeX.ModernItemIndex" and r["status"]=="verified_business_id":
            pk[r["sha256"]].add(r["business_key"])
    candidates={r["original_path"]:dict(source=r["source"],original_path=r["original_path"],sha256=r["sha256"],
                pkhex_item_candidates=sorted(pk[r["sha256"]]),status="candidate_same_bytes")
                for r in rows if r["source"]!="PKHEX" and r["kind"]=="item" and r["sha256"] in pk}
    (out/"item-crosswalk-candidates.json").write_text(json.dumps(list(candidates.values()),ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    if assets is not None:
        checked=set()
        for r in rows:
            src=safe_path(assets,r["original_path"])
            if r["original_path"] not in checked:
                if hashlib.sha256(src.read_bytes()).hexdigest()!=r["sha256"]:
                    raise ValueError("asset hash mismatch: "+r["original_path"])
                checked.add(r["original_path"])
            dest=safe_path(out,"named/"+r["named_path"])
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src,dest)
    report=dict(schema_version=1,catalog_meta=meta,sources=summary,files=len({r["original_path"] for r in rows}),
                aliases=len(rows),same_byte_item_candidates=len(candidates),materialized=assets is not None)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--item-names",type=Path)
    p.add_argument("--assets",type=Path,help="Optional verified named image copies")
    a=p.parse_args()
    print(json.dumps(export(a.db,a.out,item_names=a.item_names,assets=a.assets),ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
