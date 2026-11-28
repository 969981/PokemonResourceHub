"""SV native image namespace export and structural layout/identity evidence."""
import argparse
import collections
import hashlib
import json
import re
import shutil
import struct
import tempfile
from pathlib import Path, PurePosixPath
from resourcehub.importers.sv_ui_candidates import digest, write_json, key

REVISION="071b960b93558e4207271a645f619da98e0b5953"
GROUPS={"chara_m":"character_medium","chara_s":"character_small",
        "btl_dan_icon_chara":"battle_character_icon",
        "pokedex_capture_thum":"pokedex_thumbnail",
        "pokedex_capture_thum_dlc1":"pokedex_thumbnail_dlc1",
        "pokedex_capture_thum_dlc2":"pokedex_thumbnail_dlc2"}

def category(path):
    p=PurePosixPath(path)
    if len(p.parts)>3 and p.parts[:2]==("appli","tex") and p.suffix.lower()==".bntx":
        return GROUPS.get(p.parts[2])
    return None

def layout_sections(data):
    if len(data)<20 or data[:4] not in (b"FLYT",b"FLAN"):
        raise ValueError("unsupported layout magic")
    e={b"\xff\xfe":"<",b"\xfe\xff":">"}.get(data[4:6])
    if not e:raise ValueError("layout byte order")
    header=struct.unpack_from(e+"H",data,6)[0]
    size=struct.unpack_from(e+"I",data,12)[0]
    n=struct.unpack_from(e+"H",data,16)[0]
    if size!=len(data) or not 20<=header<=size:raise ValueError("layout bounds")
    pos=header; sections=[]
    for i in range(n):
        if pos+8>size:raise ValueError("truncated section")
        tag,sz=struct.unpack_from(e+"4sI",data,pos)
        if sz<8 or pos+sz>size:raise ValueError("section bounds")
        sections.append(dict(index=i,tag=tag.decode("ascii"),offset=pos,size=sz))
        pos+=sz
    if pos!=size:raise ValueError("layout coverage")
    return dict(magic=data[:4].decode(),version=data[8:12].hex(),sections=sections)

def identity_source(path):
    if path.startswith(("world/data/trainer/","world/data/ui/ymap/","world/data/ui/pokedex/","world/data/ui/pokeicon/")):
        return "native_table_candidate"
    if path.startswith(("chara/sav_tr/","chara/sav_uq/")):
        return "native_character_resource_candidate"
    if path.startswith("message/dat/") and re.search(r"(?:trainer|trname|trtype|chara|npc|person|resident)",path,re.I):
        return "localization_candidate"
    return None

def verified_source(root,r,local_path):
    data=local_path(root,"virtual",r["path"]).read_bytes()
    if len(data)!=r["size"] or hashlib.sha256(data).hexdigest().upper()!=r["sha256"].upper():
        raise ValueError("native source drift "+r["path"])
    return data

def run(root,decoder,out):
    from scripts.resource_pipeline.SVArchiveCore import inventory,local_path
    from scripts.resource_pipeline.SVImageBatchExport import members,decode
    rows,conflicts,_=inventory(root)
    if conflicts or len(rows)!=408641 or any(r["status"]!="OK" for r in rows.values()):
        raise ValueError("native inventory drift")
    out.mkdir(parents=True,exist_ok=False)
    png=out/"png";png.mkdir()
    exports=[];failures=[];layouts=[];sources=[]
    candidates=sorted((r for r in rows.values() if category(r["path"])),key=lambda r:r["path"])
    counts=collections.Counter(category(r["path"]) for r in candidates)
    if set(counts)!=set(GROUPS.values()):raise ValueError("missing native image namespace")
    with tempfile.TemporaryDirectory() as tmp:
        scratch=Path(tmp)
        for i,r in enumerate(candidates):
            dest=scratch/"decode"
            try:
                data=verified_source(root,r,local_path)
                parsed=members(data)
                if len(parsed)!=1 or not parsed[0]["textures"]:raise ValueError("unexpected standalone member")
                m=parsed[0]
                for a in decode(decoder,data,m,dest,scratch):
                    if a["status"]!="PNG_STRUCTURE_VERIFIED":
                        failures.append(dict(source_path=r["path"],ordinal=a["ordinal"],error=a.get("error",a["status"])))
                        continue
                    src=dest/a["file"];sha=digest(src)
                    target=png/(sha+".png")
                    if not target.exists():shutil.copyfile(src,target)
                    if digest(target)!=sha:raise ValueError("output SHA drift")
                    exports.append(dict(source_path=r["path"],source_sha256=r["sha256"],
                        source_revision=REVISION,category=category(r["path"]),ordinal=a["ordinal"],
                        texture_name=a["name"],width=a["width"],height=a["height"],
                        png=target.relative_to(out).as_posix(),png_sha256=sha,
                        resource_token=PurePosixPath(r["path"]).stem,identity_status="candidate"))
            except Exception as e:
                failures.append(dict(source_path=r["path"],error=str(e)))
            finally:
                if dest.exists():shutil.rmtree(dest)
        ui=sorted((r for r in rows.values() if r["path"].startswith("appli/data/") and PurePosixPath(r["path"]).suffix.lower() in (".arc",".sarc")),key=lambda r:r["path"])
        if len(ui)!=953:raise ValueError("UI archive inventory drift")
        for r in ui:
            try:
                data=verified_source(root,r,local_path)
                for m in members(data):
                    payload=data[m["offset"]:m["offset"]+m["size"]]
                    if payload[:4] not in (b"FLYT",b"FLAN"):continue
                    base=dict(source_path=r["path"],source_sha256=r["sha256"],member_name=m["name"],
                        member_chain=[*m.get("parent_chain",[]),m["member_index"]],member_sha256=m["sha256"])
                    try:layouts.append({**base,**layout_sections(payload),"status":"structure_parsed"})
                    except Exception as e:layouts.append({**base,"status":"unsupported_or_invalid","error":str(e)})
            except Exception as e:
                failures.append(dict(source_path=r["path"],error=str(e)))
    for r in rows.values():
        role=identity_source(r["path"])
        if role:sources.append(dict(path=r["path"],sha256=r["sha256"],size=r["size"],role=role,status="inventory_only"))
    write_json(out/"image-index.json",exports)
    write_json(out/"layout-index.json",layouts)
    write_json(out/"identity-source-index.json",sources)
    write_json(out/"failures.json",failures)
    summary=dict(source_revision=REVISION,source_counts=dict(counts),images=len(exports),
        unique_pngs=len({r["png_sha256"] for r in exports}),image_categories=dict(collections.Counter(r["category"] for r in exports)),
        layout_status=dict(collections.Counter(r["status"] for r in layouts)),identity_sources=len(sources),
        failures=len(failures),identity_status="candidate_only",atlas_crop_status="not_verified")
    write_json(out/"manifest.json",summary);print(json.dumps(summary,indent=2))
    return 2 if failures or not exports else 0

def main():
    p=argparse.ArgumentParser()
    for name in ("root","decoder","out"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    return run(a.root.resolve(),a.decoder.resolve(),a.out.resolve())

if __name__=="__main__":raise SystemExit(main())
