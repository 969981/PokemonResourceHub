"""Import HOME 4.1.0 original portraits/icons from the pinned research package.
No copy of the source assets, no claims of native GPU equivalence.
"""
import csv
import hashlib
import json
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path, PurePosixPath
from resourcehub.catalog import ROOT
from resourcehub.database import init_db
from resourcehub.importers.pkhex import png_size
from resourcehub.importers.home_extras import collect, counts as category_counts

def safe_path(root, rel):
    if "\\" in rel or ":" in rel:
        raise ValueError("invalid path")
    p=PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts or p.suffix.lower()!=".png":
        raise ValueError("invalid asset path: "+rel)
    resolved=(root / Path(*p.parts)).resolve()
    if root not in resolved.parents or not resolved.is_file():
        raise ValueError("missing or unsafe asset: "+rel)
    return resolved

def export(source, out):
    source,out=Path(source).resolve(),Path(out).resolve()
    if source==out or source in out.parents:
        raise ValueError("output must be outside source")
    lock=json.loads((ROOT/"catalog/upstreams.json").read_text())["home"]
    actual=subprocess.check_output(["git","-C",str(source),"rev-parse","HEAD"],text=True).strip()
    if actual!=lock["commit"]:
        raise ValueError("HOME source commit mismatch")
    if subprocess.check_output(["git","-C",str(source),"status","--porcelain","--untracked-files=all"],text=True).strip():
        raise ValueError("HOME checkout must be clean")
    root=source/"HomeImageResources"
    corepath=root/"core/resource_core.json"
    core=json.loads(corepath.read_text(encoding="utf-8-sig"))
    if core["schema_version"]!=1 or core["home_version"]!="4.1.0" or core["elf_sha256"]!="bdb558f795710a89aee1af7ed3b5de359a4ca0b4fef6dcdca62e597b9d45df7a":
        raise ValueError("HOME core contract mismatch")
    rows=[]; selectors=[]; keys=set(); stems=set(); paired=set(); dimension_issues=[]
    for r in core["pokemon"]:
        key=tuple(r["key"])
        if len(key)!=7 or any(type(v)!=int or not 0<=v<=0xffffffff for v in key) or key in keys or r["stem"] in stems:
            raise ValueError("invalid/duplicate HOME selector")
        keys.add(key); stems.add(r["stem"])
        for usage,field,prefix in (("portrait","portrait","pokemon/"),("box_icon","icon","pokemon_icons/")):
            rel=r[field]
            if not rel.startswith(prefix):
                raise ValueError("selector usage mismatch: "+rel)
            safe_path(root,rel)
            paired.add(rel)
            selectors.append(dict(stem=r["stem"],selector=list(key),usage=usage,path=rel,status="upstream_static_selector"))
    for folder,usage,size in (("pokemon","portrait",(512,512)),("pokemon_icons","box_icon",(112,112))):
        for path in sorted((root/folder).glob("*.png")):
            rel=path.relative_to(root).as_posix()
            data=safe_path(root,rel).read_bytes()
            width,height=png_size(data)
            if not width or not height:
                raise ValueError(f"invalid HOME PNG header {rel}")
            status="selector_bound" if rel in paired else "unpaired"
            if (width,height)!=size:
                dimension_issues.append(dict(path=rel,usage=usage,width=width,height=height,expected_width=size[0],expected_height=size[1],status="quarantined_dimension"))
                status="quarantined_dimension"
            rows.append(dict(path=rel,usage=usage,sha256=hashlib.sha256(data).hexdigest(),byte_size=len(data),width=width,height=height,status=status))
    counts={k:sum(r["usage"]==k for r in rows) for k in ("portrait","box_icon")}
    if counts!={"portrait":3538,"box_icon":3506} or len(keys)!=3506 or not paired <= {r["path"] for r in rows}:
        raise ValueError(f"HOME snapshot count mismatch: {counts}, {len(keys)}")
    pokemon_rows=list(rows)
    by_path={r["path"]:r for r in rows}
    def register(rel,usage,status,expected_hash=None):
        if rel not in by_path:
            data=safe_path(root,rel).read_bytes()
            width,height=png_size(data)
            if not width or not height: raise ValueError("invalid auxiliary PNG "+rel)
            r=dict(path=rel,usage=usage,sha256=hashlib.sha256(data).hexdigest(),byte_size=len(data),width=width,height=height,status=status)
            by_path[rel]=r
            rows.append(r)
        r=by_path[rel]
        if expected_hash and r["sha256"]!=expected_hash:
            raise ValueError("auxiliary SHA256 mismatch: "+rel)
        return r
    auxiliary=collect(root,core,register)
    out.mkdir(parents=True,exist_ok=True)
    dbpath=out/"home_resources.sqlite"
    if dbpath.exists(): raise FileExistsError(dbpath)
    init_db(dbpath)
    with closing(sqlite3.connect(dbpath)) as db,db:
        db.execute("PRAGMA foreign_keys=ON")
        src="home:"+actual
        db.execute("INSERT INTO source(id,uri,revision) VALUES (?,?,?)",(src,lock["repository"],actual))
        db.execute("INSERT INTO game_family VALUES ('HOME','Pokemon HOME')")
        db.execute("INSERT INTO game_release VALUES ('HOME:4.1.0','HOME','HOME','Switch','unknown','4.1.0','')")
        db.execute("CREATE TABLE home_image (path TEXT PRIMARY KEY, usage TEXT, sha256 TEXT REFERENCES asset(sha256), status TEXT)")
        db.execute("CREATE TABLE home_selector (selector TEXT NOT NULL, stem TEXT, usage TEXT, path TEXT REFERENCES home_image(path), status TEXT, PRIMARY KEY(selector,usage))")
        db.execute("CREATE TABLE home_auxiliary (category TEXT, namespace TEXT, native_key TEXT, variant TEXT, path TEXT REFERENCES home_image(path), raw_name TEXT, status TEXT, evidence TEXT, metadata TEXT, PRIMARY KEY(category,namespace,native_key,variant))")
        db.execute("CREATE TABLE home_dimension_issue (path TEXT PRIMARY KEY REFERENCES home_image(path), usage TEXT, width INTEGER,height INTEGER,expected_width INTEGER,expected_height INTEGER,status TEXT)")
        for r in rows:
            db.execute("INSERT OR IGNORE INTO asset VALUES (?,?,?,?,?,?)",(r["sha256"],r["byte_size"],r["width"],r["height"],"image/png",r["path"]))
            db.execute("INSERT INTO asset_origin VALUES (?,?,?,?,?)",(r["path"],r["sha256"],src,"HomeImageResources/"+r["path"],"upstream-derived PNG"))
            db.execute("INSERT INTO home_image VALUES (?,?,?,?)",(r["path"],r["usage"],r["sha256"],r["status"]))
        for r in selectors:
            db.execute("INSERT INTO home_selector VALUES (?,?,?,?,?)",(json.dumps(r["selector"],separators=(",",":")),r["stem"],r["usage"],r["path"],r["status"]))
        for r in auxiliary:
            db.execute("INSERT INTO home_auxiliary VALUES (?,?,?,?,?,?,?,?,?)",tuple(r[k] for k in ("category","namespace","native_key","variant","path","raw_name","status","evidence","metadata")))
        for r in dimension_issues:
            db.execute("INSERT INTO home_dimension_issue VALUES (?,?,?,?,?,?,?)",tuple(r[k] for k in ("path","usage","width","height","expected_width","expected_height","status")))
        if db.execute("PRAGMA foreign_key_check").fetchone(): raise ValueError("foreign key failure")
    for name,data in (("home_images",rows),("home_selectors",selectors),("home_auxiliary",auxiliary),("home_dimension_issues",dimension_issues)):
        (out/(name+".json")).write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
        with (out/(name+".csv")).open("w",encoding="utf-8",newline="") as h:
            w=csv.DictWriter(h,fieldnames=list(data[0]) if data else ["path","usage","width","height","expected_width","expected_height","status"]);w.writeheader()
            w.writerows({**r,**({"selector":json.dumps(r["selector"],separators=(",",":"))} if "selector" in r else {})} for r in data)
    report=dict(source_commit=actual,version=core["home_version"],counts=counts,selector_keys=len(keys),selector_rows=len(selectors),unpaired=sum(r["path"] not in paired for r in pokemon_rows),dimension_issues=len(dimension_issues),dimension_examples=dimension_issues[:20],auxiliary_files=len(rows)-len(pokemon_rows),auxiliary_mappings=len(auxiliary),auxiliary_categories=category_counts(auxiliary),unique_hashes=len({r["sha256"] for r in rows}),core_sha256=hashlib.sha256(corepath.read_bytes()).hexdigest())
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    return report
