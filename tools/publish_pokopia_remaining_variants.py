"""Stage M40 PNGs only after reproducing exact accepted evidence."""
import argparse,json,shutil
from pathlib import Path
from PIL import Image
from resourcehub.database.pokopia_remaining_variants import EVIDENCE,REV,digest,read_evidence
def build(upstream,dest):
    if dest.exists():raise FileExistsError(dest)
    evidence=dest/"evidence";evidence.mkdir(parents=True)
    for n in EVIDENCE:shutil.copyfile(upstream/"build/m40"/n,evidence/n)
    rows=read_evidence(evidence);records=[]
    for x in rows:
        path=Path(x["png_path"]);assert path.is_relative_to("build/m40/decoded") and ".." not in path.parts
        src=upstream/path;assert digest(src)==x["png_sha256"]
        rel="png/ui/"+src.name;target=dest/rel
        if target.exists():raise FileExistsError(target)
        with Image.open(src) as im:
            assert im.format=="PNG";w,h=im.size;im.verify()
        assert (w,h)==(int(x["crop_width"]),int(x["crop_height"]))
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,target)
        records.append({"path":rel,"category":"ui","sha256":x["png_sha256"],"width":w,"height":h,"byte_size":target.stat().st_size})
    assert len(records)==96 and len({x["path"].casefold() for x in records})==96
    (dest/"files.json").write_text(json.dumps(records,indent=2)+"\n")
    (dest/"manifest.json").write_text(json.dumps({"schema":1,"research_revision":REV,"m40_run":46120117260,"files":96,"distinct_contents":96,"sprite_records":48,"locale":"UNKNOWN","candidate_only":True,"evidence":EVIDENCE},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--upstream",type=Path,required=True);p.add_argument("--dest",type=Path,required=True);a=p.parse_args();build(a.upstream,a.dest)
