"""Contact sheets and provenance grouping from verified SV PNG candidate packages."""
import argparse
import collections
import json
from pathlib import Path
from resourcehub.importers.sv_ui_candidates import digest,write_json

def review(root,out):
    from PIL import Image,ImageDraw
    records=json.loads((root/"texture-candidates.json").read_text(encoding="utf-8"))
    manifest=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    if len(records)!=manifest["scanned"]:raise ValueError("source ledger mismatch")
    groups=collections.defaultdict(list)
    for r in records:
        if not r.get("png_sha256"):continue
        sha=r["png_sha256"]
        if r["png"]!="png/"+sha+".png" or digest(root/r["png"])!=sha:
            raise ValueError("image hash drift")
        groups[sha].append(r)
    if len(groups)!=manifest["unique_pngs"] or sum(map(len,groups.values()))!=manifest["verified_pngs"]:
        raise ValueError("image inventory mismatch")
    out.mkdir(parents=True,exist_ok=False)
    ordered=sorted(groups.items())
    report=[]
    for i,(sha,rows) in enumerate(ordered):
        report.append(dict(sheet_index=i+1,sha256=sha,records=len(rows),
            categories=dict(collections.Counter(r["category"] for r in rows)),
            sources=sorted({r["source_path"] for r in rows}),
            texture_names=sorted({r["name"] for r in rows})))
    for start in range(0,len(ordered),48):
        chunk=ordered[start:start+48]
        sheet=Image.new("RGB",(6*180,((len(chunk)+5)//6)*168),"#f4f4f4")
        draw=ImageDraw.Draw(sheet)
        for j,(sha,rows) in enumerate(chunk):
            x=(j%6)*180;y=(j//6)*168
            with Image.open(root/"png"/(sha+".png")) as src:
                im=src.convert("RGBA");im.thumbnail((160,132))
                sheet.paste(im,(x+(180-im.width)//2,y+(132-im.height)//2),im)
            draw.text((x+5,y+134),f"{start+j+1:03d} {sha[:10]}",fill="black")
            draw.text((x+5,y+148),f"{len(rows)} refs",fill="black")
        sheet.save(out/f"contact-sheet-{start//48+1:02d}.png")
    write_json(out/"duplicate-sources.json",report)
    unresolved=[r for r in records if not r.get("png_sha256")]
    write_json(out/"remaining-textures.json",unresolved)
    print(json.dumps(dict(unique_pngs=len(groups),records=sum(map(len,groups.values())),
        remaining=len(unresolved),remaining_categories=dict(collections.Counter(r["category"] for r in unresolved))),indent=2))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();review(a.root,a.out)
if __name__=="__main__":main()
