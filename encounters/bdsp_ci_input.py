"""CI-only: download one already-public pinned native BDSP container into a temp directory."""
import hashlib
import json
from pathlib import Path
import sys
import urllib.request
from urllib.parse import quote
from bdsp_unity_locator import HERE

def main(root):
    root=Path(root).resolve()
    if HERE.parent in (root,*root.parents):
        raise ValueError("temporary source must be outside Hub")
    manifest=json.loads((HERE/"manifest.json").read_text(encoding="utf-8"))
    meta,=[r for r in manifest["payload_index"] if r["game"]=="BDSP" and r["path"].endswith("/UnderGround/data/ugdata")]
    if meta["repository"]!="969981/BDSP_Resources":
        raise ValueError("unexpected upstream")
    url="https://raw.githubusercontent.com/"+meta["repository"]+"/"+meta["commit"]+"/"+quote(meta["path"],safe="/")
    with urllib.request.urlopen(url,timeout=60) as response:
        raw=response.read(meta["bytes"]+1)
    if len(raw)!=meta["bytes"] or hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=meta["git_blob"]:
        raise ValueError("native source mismatch")
    p=(root/meta["path"]).resolve()
    if root not in p.parents:
        raise ValueError("unsafe path")
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("xb") as f:
        f.write(raw)
    if "--full" in sys.argv[2:]:
        from bdsp_masterdata_inventory import read_input
        for kind in ("masterdatas","gamesettings"):
            data,meta=read_input(kind)
            target=(root/meta["path"]).resolve()
            if root not in target.parents:
                raise ValueError("unsafe path")
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open("xb") as f:
                f.write(data)
    print("Pinned BDSP source verified; no payload published.")

if __name__=="__main__":
    main(sys.argv[1])
