"""Stage explicitly pinned completed CI artifacts into a local verification snapshot."""
import json,shutil
from pathlib import Path
from resourcehub.database.modern import verify_package,package_specs
root=Path("snapshot/image-assets")
lock=json.loads(Path("catalog/modern_image_sources.json").read_text())["validated_artifact_input"]["packages"]
for key in lock:
    game,group=key.split("/")
    package=Path("modern-download")/("modern-"+game+"-"+group)
    m,_,_=verify_package(package,package_specs())
    if (m["game"],m["group"])!=(game,group): raise ValueError("unexpected package identity")
    dest=root/game/m["version"]/group
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copytree(package,dest)
