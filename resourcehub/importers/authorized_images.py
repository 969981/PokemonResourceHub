"""Authorized image-only packages: source evidence and explicit partial coverage."""
import argparse
import hashlib
import json
import shutil
import struct
import zipfile
from pathlib import Path
from resourcehub.database.modern import png_size
from resourcehub.database.unified import safe_path

REVISIONS={"LA":"ae620d84d6ea45efe1e7e26bdc74bf307170bdc7","BDSP":"850812f0fca325221db4deea554a0df9379bfda2"}
VERSIONS={"LA":"1.1.1","BDSP":"1.3.0"}

def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()

def sarc_members(data):
    """Read SARC SFAT/SFNT with strict bounds; unnamed entries keep hash IDs."""
    if len(data)<0x20 or data[:4]!=b"SARC":
        raise ValueError("not SARC")
    endian={b"\xfe\xff":">",b"\xff\xfe":"<"}.get(data[6:8])
    if endian is None: raise ValueError("bad BOM")
    u16=lambda p:struct.unpack_from(endian+"H",data,p)[0]
    u32=lambda p:struct.unpack_from(endian+"I",data,p)[0]
    header=u16(4); size=u32(8); start=u32(12)
    if size!=len(data) or not 0x14<=header<=len(data)-12 or data[header:header+4]!=b"SFAT":
        raise ValueError("bad SARC header")
    fat_size=u16(header+4); n=u16(header+6)
    if fat_size<12: raise ValueError("bad SFAT")
    nodes=header+fat_size; names=nodes+16*n
    if not names+8<=start<=size or data[names:names+4]!=b"SFNT":
        raise ValueError("bad SFNT")
    namebase=names+u16(names+4)
    if not names+8<=namebase<=start: raise ValueError("bad SFNT length")
    for i in range(n):
        pos=nodes+i*16
        h,flags,lo,hi=struct.unpack_from(endian+"IIII",data,pos)
        if not 0<=lo<=hi<=size-start: raise ValueError("bad member range")
        name=f"{h:08x}-{i}"
        if flags>>24:
            a=namebase+(flags&0xffffff)*4
            b=data.find(b"\0",a,start)
            if not namebase<=a<b<start: raise ValueError("bad member name")
            name=data[a:b].decode("utf-8")
        yield name,data[start+lo:start+hi]

def stage_la(source,stage,ledger):
    groups=("res_pokemon","res_item","icon_ball","icon_type","icon_type_affinity","icon_language","icon_sick","box","common_marking","status","uikit")
    stage.mkdir(parents=True,exist_ok=False)
    records=[]
    for group in groups:
        root=source/group
        if not root.is_dir(): raise ValueError("missing LA source "+group)
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in (".arc",".bntx"): continue
            rel=p.relative_to(source).as_posix()
            data=p.read_bytes()
            entry={"source_path":rel,"source_sha256":hashlib.sha256(data).hexdigest(),"members":[]}
            try:
                if data[:4]==b"BNTX": members=[(p.name,data)]
                else: members=list(sarc_members(data))
                for i,(name,b) in enumerate(members):
                    if b[:4]!=b"BNTX":continue
                    dest=f"{rel}/{i:05d}.bntx"
                    f=safe_path(stage,dest);f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
                    entry["members"].append({"staged":dest,"native_member":name,"sha256":hashlib.sha256(b).hexdigest()})
                entry["status"]="staged" if entry["members"] else "no_direct_bntx"
            except (ValueError,UnicodeError,struct.error) as e:
                entry["status"]="unsupported_archive";entry["error"]=str(e)
            records.append(entry)
    ledger.write_text(json.dumps(records,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def la_package(stage_ledger,converted,decode_ledger,out):
    records=json.loads(stage_ledger.read_text(encoding="utf-8"))
    decoded={x["source_member"]:x for x in (json.loads(l) for l in decode_ledger.read_text(encoding="utf-8").splitlines() if l.strip())}
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for entry in records:
        for member in entry["members"]:
            rel=member["staged"]
            rec=decoded.get(rel)
            if rec is None or rec.get("source_sha256")!=member["sha256"]:
                raise ValueError("missing or mismatched decoder evidence "+rel)
            folder=safe_path(converted,rel+"/converted")
            member["decode_status"]=rec["state"]
            if rec["state"] not in ("VERIFIED","PARTIAL"):continue
            meta=json.loads((folder/"conversion.json").read_text(encoding="utf-8"))
            if meta["source_sha256"]!=member["sha256"]:raise ValueError("conversion source hash mismatch")
            for t in meta["textures"]:
                if t["state"]!="VERIFIED":continue
                name=t["output_name"]
                f=safe_path(folder,name)
                if sha(f)!=t["output_sha256"]:raise ValueError("PNG hash mismatch")
                dest="png/"+rel+"/"+name
                add(out,f,dest,rows,{"source_path":entry["source_path"],"source_sha256":entry["source_sha256"],"native_member":member["native_member"],"native_member_sha256":member["sha256"],"texture_index":t.get("index"),"texture_name":t.get("name"),"mapping_status":"candidate"})
    finish("LA",out,rows,records)

def add(out,src,rel,rows,evidence):
    dest=safe_path(out,rel)
    if dest.exists():raise ValueError("duplicate output path")
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,dest)
    w,h=png_size(dest)
    rows.append(dict(path=rel,sha256=sha(dest),byte_size=dest.stat().st_size,width=w,height=h,**evidence))

def bdsp_package(source,out):
    import UnityPy
    from PIL import Image
    out.mkdir(parents=True,exist_ok=False)
    rows,records=[],[]
    for group in ("textures","shareduiassets","ui"):
        root=source/group
        if not root.is_dir():raise ValueError("missing BDSP source "+group)
        for p in sorted(root.rglob("*")):
            if not p.is_file():continue
            rel=p.relative_to(source).as_posix()
            entry={"source_path":rel,"source_sha256":sha(p),"objects":0,"failures":[]}
            try:
                env=UnityPy.load(str(p))
                for obj in env.objects:
                    typ=obj.type.name
                    if typ not in ("Sprite","Texture2D"):continue
                    entry["objects"]+=1
                    try:
                        data=obj.read()
                        image=data.image.convert("RGBA")
                        import io
                        buf=io.BytesIO()
                        image.save(buf,format="PNG")
                        with Image.open(io.BytesIO(buf.getvalue())) as check:
                            if check.convert("RGBA").tobytes()!=image.tobytes():raise ValueError("pixel roundtrip mismatch")
                        serial=getattr(obj.assets_file,"name","unknown")
                        ident=hashlib.sha256(str(serial).encode()).hexdigest()[:24]
                        dest="png/"+rel+"/"+ident+"/"+str(obj.path_id)+".png"
                        target=safe_path(out,dest)
                        if target.exists():raise ValueError("duplicate Unity object")
                        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(buf.getvalue())
                        rows.append(dict(path=dest,sha256=sha(target),byte_size=target.stat().st_size,width=image.width,height=image.height,source_path=rel,source_sha256=entry["source_sha256"],serialized_file=str(serial),path_id=obj.path_id,object_type=typ,object_name=getattr(data,"m_Name",""),mapping_status="candidate"))
                    except Exception as e:
                        entry["failures"].append({"path_id":obj.path_id,"error":str(e)})
                entry["status"]="partial" if entry["failures"] else "scanned"
            except Exception as e:
                entry["status"]="failed_bundle";entry["error"]=str(e)
            records.append(entry)
    finish("BDSP",out,rows,records)

def finish(game,out,rows,records):
    if not rows:raise ValueError("no verified images")
    if len({r["path"] for r in rows})!=len(rows):raise ValueError("duplicate image paths")
    (out/"files.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (out/"source-audit.json").write_text(json.dumps(records,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    m=dict(schema_version=1,game=game,version=VERSIONS[game],source_revision=REVISIONS[game],files=len(rows),unique_hashes=len({r["sha256"] for r in rows}),coverage_status="partial_targeted_export",mapping_status="candidate",redistribution_status="owner_confirmed",files_sha256=sha(out/"files.json"),audit_sha256=sha(out/"source-audit.json"))
    (out/"manifest.json").write_text(json.dumps(m,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(m,indent=2))

def verify(folder):
    m=json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    game=m["game"]
    if m["source_revision"]!=REVISIONS[game] or m["version"]!=VERSIONS[game] or m["redistribution_status"]!="owner_confirmed":raise ValueError("identity mismatch")
    if sha(folder/"files.json")!=m["files_sha256"] or sha(folder/"source-audit.json")!=m["audit_sha256"]:raise ValueError("evidence drift")
    rows=json.loads((folder/"files.json").read_text(encoding="utf-8"))
    actual={p.relative_to(folder).as_posix() for p in (folder/"png").rglob("*.png")}
    if len(rows)!=m["files"] or len(actual)!=len(rows) or actual!={r["path"] for r in rows}:raise ValueError("inventory drift")
    if len({r["sha256"] for r in rows})!=m["unique_hashes"]:raise ValueError("unique count drift")
    for r in rows:
        p=safe_path(folder,r["path"])
        if sha(p)!=r["sha256"] or p.stat().st_size!=r["byte_size"] or png_size(p)!=(r["width"],r["height"]):raise ValueError("image drift")
    return m

def publish(folder,destination,release):
    m=verify(folder)
    target=destination/"image-assets"/m["game"]/m["version"]/("business-images" if m["game"]=="LA" else "auxiliary")
    if target.exists():
        if verify(target)!=m:raise ValueError("existing package differs; use versioned revision")
    else:
        shutil.copytree(folder,target)
        verify(target)
    release.mkdir(parents=True,exist_ok=True)
    archive=release/(m["game"]+"-"+m["version"]+"-images.zip")
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(target.rglob("*")):
            if p.is_file():z.write(p,p.relative_to(target).as_posix())
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:raise ValueError("archive integrity failure")
    if archive.stat().st_size>=2*1024**3:raise ValueError("release archive exceeds limit; split required")
    (release/(archive.name+".sha256")).write_text(sha(archive)+"  "+archive.name+"\n",encoding="utf-8")
    print(json.dumps(m,indent=2))

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="cmd",required=True)
    for name,fields in [("stage-la",("source","stage","ledger")),("package-la",("stage-ledger","converted","decode-ledger","out")),("package-bdsp",("source","out")),("publish",("folder","destination","release"))]:
        s=sub.add_parser(name)
        for field in fields:s.add_argument("--"+field,type=Path,required=True)
    a=p.parse_args()
    if a.cmd=="stage-la":stage_la(a.source,a.stage,a.ledger)
    elif a.cmd=="package-la":la_package(a.stage_ledger,a.converted,a.decode_ledger,a.out)
    elif a.cmd=="package-bdsp":bdsp_package(a.source,a.out)
    else:publish(a.folder,a.destination,a.release)
if __name__=="__main__":main()
