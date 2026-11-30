"""Audit and optionally convert declared BGM media in pinned local Wwise packages."""
import argparse
import hashlib
import json
import tempfile
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
if __package__:
    from .convert_bgm_allowlist import git_blob_sha1
    from .import_audio_local import decode, sha256
    from .audio_name_evidence import wem_header
    from .wwise_audio_index import hirc_index, pck_index
    from .audio_split_archive import recover
else:
    from convert_bgm_allowlist import git_blob_sha1
    from import_audio_local import decode, sha256
    from audio_name_evidence import wem_header
    from wwise_audio_index import hirc_index, pck_index
    from audio_split_archive import recover

ROOT=Path(__file__).resolve().parents[1]

def pinned(root,e):
    rel=PurePosixPath(e["path"])
    if rel.is_absolute() or ".." in rel.parts or "\\" in e["path"] or ":" in e["path"]:
        raise ValueError("unsafe pinned path")
    path=root.joinpath(*rel.parts)
    if not path.is_file() or path.is_symlink() or root not in path.resolve().parents:
        raise ValueError("missing or unsafe pinned file: "+rel.name)
    if path.stat().st_size!=e["size"] or git_blob_sha1(path)!=e["git_blob"]:
        raise ValueError("pinned file mismatch: "+rel.name)
    return path

def declared_sources(index):
    """Keep declared media and stream modes; do not classify runtime songs."""
    sources=defaultdict(set)
    for s in index["sound_sources"]:
        if s["media_id"] is not None:
            sources[s["media_id"]].add(s["stream_type"])
    for track in index["music_tracks"]:
        for s in track.get("sources",[]):
            if s.get("media_id") is not None:
                sources[s["media_id"]].add(s["stream_type"])
    return sources

def match_package(sources, entries):
    by_id=defaultdict(list)
    for e in entries:
        if e["section"]=="stream":
            by_id[int(e["media_id"])].append(e)
    rows=[]
    for mid,modes in sorted(sources.items()):
        candidates=by_id[mid]
        rows.append(dict(media_id=str(mid),stream_types=sorted(modes),candidates=candidates,
                         status="unique_stream_candidate" if len(candidates)==1 else
                         "ambiguous_stream" if candidates else "missing_stream_or_embedded"))
    return rows

def inspect_package(package, sources, out, convert=False, fmt="flac",
                    decoder="vgmstream-cli", ffmpeg="ffmpeg", ffprobe="ffprobe"):
    with package.open("rb") as stream:
        entries=pck_index(stream)
        rows=match_package(sources,entries)
        for row in rows:
            if row["status"]!="unique_stream_candidate":
                continue
            e=row["candidates"][0]
            try:
                # Stream only selected BGM payloads to temporary local files.
                with tempfile.TemporaryDirectory(dir=out) as td:
                    wem=Path(td)/(row["media_id"]+".wem")
                    stream.seek(e["offset"])
                    left=e["size"]
                    digest=hashlib.sha256()
                    with wem.open("wb") as f:
                        while left:
                            block=stream.read(min(left,1024*1024))
                            if not block:
                                raise ValueError("short package payload")
                            f.write(block)
                            digest.update(block)
                            left-=len(block)
                    row["media_sha256"]=digest.hexdigest()
                    with wem.open("rb") as f:
                        row["wem_header"]=wem_header(f)
                    row["status"]="container_verified"
                    if convert:
                        decode(wem,row,out,decoder,ffmpeg,fmt,ffprobe)
            except (ValueError,OSError) as exc:
                row.update(status="payload_failed",error=str(exc))
    return dict(package_entries=len(entries),declared_media=len(sources),
                status_counts=dict(Counter(r["status"] for r in rows)),entries=rows)

def audit(source,root,out,convert=False,fmt="flac",sevenzip="7z"):
    root,out=root.resolve(),out.resolve()
    if not root.is_dir() or root==out or root in out.parents or out in root.parents:
        raise ValueError("input and output must be separate directory trees")
    bank=pinned(root,source["bank"])
    parts=[pinned(root,e) for e in source["package_files"]]
    index=hirc_index(bank.read_bytes())
    sources=declared_sources(index)
    if not sources:
        raise ValueError("no declared BGM media")
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as td:
        if source["archive"]:
            package=Path(td)/source["package_name"]
            recovered=recover(list(enumerate(parts,1)),source["package_name"],package,sevenzip)
        else:
            if len(parts)!=1:
                raise ValueError("expected one package")
            package=parts[0]
            recovered=None
        result=inspect_package(package,sources,out,convert,fmt)
        result.update(schema_version=1,game=source["game"],revision=source["revision"],
                      repository=source["repository"],bank_blob=source["bank"]["git_blob"],
                      package_sha256=sha256(package),archive_recovery=recovered,
                      package_sources=source["package_files"],playback_simulated=False)
    target=out/"package_bgm_audit.json"
    temp=out/"package_bgm_audit.tmp"
    temp.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    temp.replace(target)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--game",choices=("HOME","SWSH"),required=True)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--convert",action="store_true")
    p.add_argument("--format",choices=("wav","flac","opus"),default="flac")
    p.add_argument("--sevenzip",default="7z")
    args=p.parse_args()
    registry=json.loads((ROOT/"catalog/audio_bgm_packages.json").read_text(encoding="utf-8"))
    source=next(s for s in registry["sources"] if s["game"]==args.game)
    r=audit(source,args.input,args.out,args.convert,args.format,args.sevenzip)
    print(json.dumps(dict(declared_media=r["declared_media"],package_entries=r["package_entries"],
                          status_counts=r["status_counts"]),sort_keys=True))
    # Missing/ambiguous streams may be embedded, but never count them as converted.
    good="decoded" if args.convert else "container_verified"
    return int(r["status_counts"].get(good,0)!=r["declared_media"])

if __name__=="__main__":
    raise SystemExit(main())
