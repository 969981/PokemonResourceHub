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

def validate_swsh_uv(source, records):
    summary=json.loads((source/"manifest.json").read_text(encoding="utf-8"))
    counts=summary["counts"]
    if (summary["errors"]!=0 or counts["assets"]!=15407
            or counts["png_links"]!=counts["assets"]
            or counts["flyt_seen"]!=counts["flyt_PARSED"]
            or summary["uv_rect_candidates"]!=len(records)
            or not records):
        raise ValueError("incomplete SWSH UV audit")
    if any(type(r.get("full_texture")) is not bool for r in records):
        raise ValueError("missing or invalid full_texture classification")
    subrects=[r for r in records if not r["full_texture"]]
    if summary["subrect_candidates"]!=len(subrects):
        raise ValueError("SWSH subrect count mismatch")
    if any(not r.get("local_png") for r in subrects):
        raise ValueError("missing SWSH subrect PNG")
    return summary,subrects

def stage(game,source,out):
    out.mkdir(parents=True,exist_ok=False)
    result=[]
    if game=="SWSH":
        records=rows(source/"atlas_uv_candidates.jsonl")
        summary,subrects=validate_swsh_uv(source,records)
        if not subrects:
            audit=dict(schema_version=1,game=game,version=a.VERSIONS[game],
                       source_revision=a.REVISIONS[game],status="no_subrect_candidates",
                       files=0,coverage_status="partial_static_uv_audit",
                       mapping_status="unresolved",
                       upstream_manifest_sha256=a.sha(source/"manifest.json"),
                       uv_ledger_sha256=a.sha(source/"atlas_uv_candidates.jsonl"),
                       upstream_summary=summary)
            (out/"zero-delta-audit.json").write_text(json.dumps(audit,indent=2)+"\n",encoding="utf-8")
            (out/"source-audit.json").write_text(json.dumps(records,indent=2)+"\n",encoding="utf-8")
            print(json.dumps(audit,indent=2))
            return
        from PIL import Image
        import hashlib
        for r in subrects:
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
