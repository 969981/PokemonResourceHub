"""Audit multiple pinned Wwise packages together, without guessing package precedence."""
import argparse
import json
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
if __package__:
    from .audio_media_evidence import audit_evidence
    from .audio_payload_selection import process
    from .audio_nested_banks import inventory
    from .audio_package_music_graph import build
    from .audio_music_composition import build as build_composition
    from .audio_package_database import write_audit
    from .audio_bgm_package import pinned, declared_sources
    from .audio_split_archive import recover
    from .wwise_audio_index import hirc_index, pck_index
    from .import_audio_local import sha256
else:
    from audio_media_evidence import audit_evidence
    from audio_payload_selection import process
    from audio_nested_banks import inventory
    from audio_package_music_graph import build
    from audio_music_composition import build as build_composition
    from audio_package_database import write_audit
    from audio_bgm_package import pinned, declared_sources
    from audio_split_archive import recover
    from wwise_audio_index import hirc_index, pck_index
    from import_audio_local import sha256

ROOT=Path(__file__).resolve().parents[1]

def plan(sources, package_entries):
    by_id=defaultdict(list)
    for name, entries in package_entries.items():
        for e in entries:
            if e["section"]=="stream":
                by_id[int(e["media_id"])].append(dict(e,package=name))
    result=[]
    for mid, modes in sorted(sources.items()):
        matches=by_id[mid]
        result.append(dict(media_id=str(mid),stream_types=sorted(modes),
                           candidates=matches,status="unique_stream_candidate" if len(matches)==1
                           else "ambiguous_stream" if matches else "missing_stream_or_embedded"))
    return result

def audit_packages(source,root,out,convert=False,fmt="flac",sevenzip="7z",resume=False):
    root,out=root.resolve(),out.resolve()
    if not root.is_dir() or root==out or root in out.parents or out in root.parents:
        raise ValueError("input and output must be separate directory trees")
    bank=pinned(root,source["bank"])
    specs=source["packages"]
    if not specs or len({p["name"] for p in specs})!=len(specs):
        raise ValueError("missing or duplicate packages")
    inputs=[(p,[pinned(root,e) for e in p["files"]]) for p in specs]
    bank_data=bank.read_bytes()
    index=hirc_index(bank_data)
    sources=declared_sources(index)
    if not sources:
        raise ValueError("no declared BGM media")
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as td:
        paths, inventories, lineage = {},{},[]
        for i,(spec,files) in enumerate(inputs):
            name=spec["name"]
            if Path(name).name!=name or not name.endswith(".pck") or not files:
                raise ValueError("invalid package name")
            recovery=None
            if spec["archive"]:
                folder=Path(td)/str(i)
                folder.mkdir()
                path=folder/name
                recovery=recover(list(enumerate(files,1)),name,path,sevenzip)
            else:
                if len(files)!=1:
                    raise ValueError("expected one direct package")
                path=files[0]
            with path.open("rb") as stream:
                entries=pck_index(stream)
            paths[name]=path
            inventories[name]=entries
            lineage.append(dict(package=name,package_sha256=sha256(path),entries=len(entries),
                                archive_recovery=recovery,source_files=spec["files"]))
        rows=plan(sources,inventories)
        evidence=audit_evidence(bank_data,rows,paths)
        nested=inventory(paths,inventories,sources)
        conversion=process(rows,index["bank_version"],bank_data,paths,out,convert,fmt,resume)
        name_audit=json.loads((ROOT/"catalog/audio_name_media_audit.json").read_text(encoding="utf-8"))["la"]
        graph=build(index,nested,rows,source,name_audit)
        composition=build_composition(index,nested,graph,rows)
        result=dict(schema_version=10,music_composition=composition,music_event_graph=graph,payload_identity_summary=evidence,conversion_summary=conversion,
                    nested_bank_inventory=nested,
                    bank_version=index["bank_version"],game=source["game"],version=source["version"],
                    repository=source["repository"],revision=source["revision"],
                    bank_blob=source["bank"]["git_blob"],packages=lineage,
                    declared_media=len(sources),status_counts=dict(Counter(r["status"] for r in rows)),
                    entries=rows,playback_simulated=False)
    write_audit(result,out)
    tmp=out/"multi_package_bgm_audit.tmp"
    tmp.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    tmp.replace(out/"multi_package_bgm_audit.json")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--game",choices=("HOME","SWSH","LA","SV","ZA"),required=True)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--convert",action="store_true")
    p.add_argument("--resume",action="store_true",help="reuse verified local conversions")
    p.add_argument("--format",choices=("wav","flac","opus"),default="flac")
    p.add_argument("--sevenzip",default="7z")
    args=p.parse_args()
    registry=json.loads((ROOT/"catalog/audio_multi_packages.json").read_text(encoding="utf-8"))
    source=next(s for s in registry["sources"] if s["game"]==args.game)
    r=audit_packages(source,args.input,args.out,args.convert,args.format,args.sevenzip,args.resume)
    print(json.dumps(dict(game=r["game"],declared_media=r["declared_media"],
                          packages=len(r["packages"]),status_counts=r["status_counts"]),sort_keys=True))
    return int(r["status_counts"].get("decoded" if args.convert else "container_verified",0)!=r["declared_media"])

if __name__=="__main__":
    raise SystemExit(main())
