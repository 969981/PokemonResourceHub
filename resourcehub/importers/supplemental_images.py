"""Stage verified SWSH UV crops and LGPE decoded textures without guessed IDs."""
import argparse
import json
from pathlib import Path
from resourcehub.importers import authorized_images as a
from resourcehub.database.unified import safe_path
a.REVISIONS.update(SWSH="becac49d005d40d0f97e6652a34cc313e739cf2b",LGPE="e193643b3261dd6b11075956627f61a1ed8cd13f")
a.VERSIONS.update(SWSH="1.3.2",LGPE="1.0.2")

def rows(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]

def stage(game,source,out):
    out.mkdir(parents=True,exist_ok=False)
    result=[]
    if game=="SWSH":
        from PIL import Image
        import hashlib
        records=rows(source/"atlas_uv_candidates.jsonl")
        for r in records:
            if r.get("full_texture") or not r.get("local_png"):continue
            path=safe_path(source,r["local_png"])
            with Image.open(path) as im:
                if hashlib.sha256(im.tobytes()).hexdigest()!=r["rgba_sha256"]:raise ValueError("UV crop pixel hash mismatch")
                x0,y0,x1,y1=r["box"]
                if im.size!=(x1-x0,y1-y0):raise ValueError("UV crop dimensions mismatch")
            a.add(out,path,"png/"+path.name,result,{"source_path":r["source_path"],"native_evidence":r,"mapping_status":"candidate","usage":"raw_uv_crop_not_rendered"})
    elif game=="LGPE":
        records=rows(source/"texture-index.jsonl")
        seen=set()
        for r in records:
            if r["status"]!="RAW_RGBA":continue
            rel=r["png"]
            path=safe_path(source,rel)
            if a.sha(path)!=r["png_sha256"]:raise ValueError("LGPE PNG hash mismatch")
            if rel in seen:continue
            seen.add(rel)
            a.add(out,path,"png/"+path.name,result,{"source_path":r["source"],"native_evidence":r,"mapping_status":"candidate","usage":"raw_texture_not_rendered"})
    else:raise ValueError("unexpected game")
    a.finish(game,out,result,records)

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="cmd",required=True)
    s=sub.add_parser("stage");s.add_argument("--game",choices=["SWSH","LGPE"],required=True)
    for field in ("source","out"):s.add_argument("--"+field,type=Path,required=True)
    s=sub.add_parser("publish")
    for field in ("folder","destination","release"):s.add_argument("--"+field,type=Path,required=True)
    arg=p.parse_args()
    if arg.cmd=="stage":stage(arg.game,arg.source,arg.out)
    else:a.publish(arg.folder,arg.destination,arg.release)
if __name__=="__main__":main()
