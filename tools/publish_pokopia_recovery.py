"""Stage only reproducible, previously accepted native PNGs and evidence."""
import argparse,json,shutil
from pathlib import Path
from PIL import Image
from resourcehub.database.pokopia_recovery import EVIDENCE,REV,digest,evidence
def build(upstream,dest):
    if dest.exists():raise FileExistsError(dest)
    ev=dest/"evidence";ev.mkdir(parents=True)
    for name in EVIDENCE:
        stage="m36" if name=="recovered-images.csv" else "m37"
        shutil.copyfile(upstream/"build"/stage/name,ev/name)
    data=evidence(ev);records=[];images={}
    def add(src,rel,cat,h,pid=None):
        assert digest(src)==h
        target=dest/rel
        if target.exists():raise FileExistsError(target)
        with Image.open(src) as im:
            assert im.format=="PNG";w,ht=im.size;im.verify()
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,target)
        records.append({"path":rel,"category":cat,"sha256":h,"width":w,"height":ht,"byte_size":target.stat().st_size,"portrait_id":pid})
    for row in data["recovered-images.csv"]:
        path=Path(row["png_path"]);assert path.is_relative_to("build/m36/decoded") and ".." not in path.parts
        src=upstream/path;h=row["png_sha256"];assert h not in images
        cat="pokemon" if row["source_kind"]=="pokemon" else "ui"
        add(src,"png/"+cat+"/"+src.name,cat,h);images[h]=src
    assert len(images)==492
    for x in data["recovered-62-portrait-evidence.csv"]:
        pid=int(x["portrait_reference_id"]);h=x["png_sha256"]
        assert x["gameplay_id_verified"]=="0"
        add(images[h],f"png/villager/portrait_{pid:04d}__{images[h].name}","villager",h,pid)
    assert len(records)==554 and len({x["path"].casefold() for x in records})==554
    (dest/"files.json").write_text(json.dumps(records,ensure_ascii=False,indent=2)+"\n")
    (dest/"manifest.json").write_text(json.dumps({"schema":1,"research_revision":REV,"m36_run":46115451653,"m37_run":46115769798,"files":554,"decoded_pngs":492,"candidate_only":True,"evidence":EVIDENCE},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--upstream",type=Path,required=True);p.add_argument("--dest",type=Path,required=True);a=p.parse_args();build(a.upstream,a.dest)
