"""Verified local-only BGM conversion using a pinned source manifest."""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path, PurePosixPath

if __package__:
    from .import_audio_local import decode, sha256
    from .audio_name_evidence import wem_header
    from .audio_conversion_cache import fingerprint, reuse, store
else:
    from import_audio_local import decode, sha256
    from audio_name_evidence import wem_header
    from audio_conversion_cache import fingerprint, reuse, store

ROOT = Path(__file__).resolve().parents[1]

def git_blob_sha1(path):
    h = hashlib.sha1()
    h.update(("blob %d\0" % path.stat().st_size).encode("ascii"))
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def check_entry(root, entry):
    rel = PurePosixPath(entry["path"])
    if (rel.is_absolute() or ".." in rel.parts or "\\" in entry["path"] or ":" in entry["path"]
            or rel.name != entry["media_id"] + ".wem"
            or not re.fullmatch(r"[0-9]+", entry["media_id"])):
        raise ValueError("invalid allowlist path or media ID")
    path = root.joinpath(*rel.parts)
    if not path.is_file() or path.is_symlink() or root not in path.resolve().parents:
        raise ValueError("missing or unsafe input")
    if path.stat().st_size != entry["size"] or git_blob_sha1(path) != entry["git_blob"]:
        raise ValueError("pinned source size or Git blob mismatch")
    with path.open("rb") as f:
        header = wem_header(f)
    return path, header

def summarize(rows):
    decoded = [r for r in rows if r["status"] == "decoded"]
    hashes = {r["output_sha256"] for r in decoded if r.get("output_sha256")}
    return dict(expected=len(rows), status_counts=dict(Counter(r["status"] for r in rows)),
                decoded=len(decoded), unique_output_hashes=len(hashes),
                cache_hits=sum(r.get('conversion_cache') == 'verified_hit' for r in decoded),
                loop_bounds_valid=sum(r.get("loop_evidence", {}).get("status") == "bounds_valid" for r in decoded),
                loop_tags_verified=sum(r.get("loop_evidence", {}).get("preservation") ==
                                       "manifest_and_verified_flac_tags" for r in decoded),
                pcm_exact=sum(r.get("pcm_validation", {}).get("status") == "pcm_exact" for r in decoded),
                total_decoded_seconds=sum(r["pcm_validation"]["output_pcm"]["samples"] /
                                          r["pcm_validation"]["output_pcm"]["sample_rate"]
                                          for r in decoded if "pcm_validation" in r))

def write_report(out, registry, rows, status):
    report = dict(schema_version=1, game=registry["game"], version=registry["version"],
                  repository=registry["repository"], revision=registry["revision"],
                  status=status, summary=summarize(rows), entries=rows)
    tmp = out / "bgm_conversion.tmp"
    tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(out / "bgm_conversion.json")
    return report

def convert_allowlist(registry, source_root, out, fmt="flac", convert=False,
                      decoder="vgmstream-cli", ffmpeg="ffmpeg", ffprobe="ffprobe", resume=False):
    root, out = source_root.resolve(), out.resolve()
    if not root.is_dir() or root == out or root in out.parents or out in root.parents:
        raise ValueError("input and output must be separate directory trees")
    entries = registry["entries"]
    if not entries or len({e["media_id"] for e in entries}) != len(entries):
        raise ValueError("empty or duplicate media allowlist")
    out.mkdir(parents=True, exist_ok=True)
    rows, paths = [], []
    for e in entries:
        row = dict(e, status="preflight_failed")
        try:
            path, header = check_entry(root, e)
            row.update(status="source_verified", wem_header=header, media_sha256=sha256(path))
            paths.append((path, row))
        except (OSError, ValueError) as exc:
            row["error"] = str(exc)
        rows.append(row)
    if len(paths) != len(entries):
        return write_report(out, registry, rows, "preflight_failed")
    if not convert:
        return write_report(out, registry, rows, "source_verified")
    signature = fingerprint(decoder, ffmpeg, ffprobe) if resume else None
    for path, row in paths:
        # Recheck immediately before decoding; report changed source instead of using stale data.
        try:
            check_entry(root, row)
        except (OSError, ValueError) as exc:
            row.update(status="decode_failed", error=str(exc))
            continue
        if resume and reuse(out, row, fmt, signature, ffmpeg, ffprobe):
            continue
        decode(path, row, out, decoder, ffmpeg, fmt, ffprobe)
        if resume and row["status"] == "decoded":
            row["conversion_cache"] = "fresh"
            try:
                store(out, row, fmt, signature)
            except (OSError, ValueError) as exc:
                row["cache_warning"] = str(exc)
    status = "decoded" if all(r["status"] == "decoded" for r in rows) else "decode_failed"
    return write_report(out, registry, rows, status)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--allowlist", type=Path, default=ROOT/"catalog/audio_lgpe_bgm_allowlist.json")
    p.add_argument("--convert", action="store_true")
    p.add_argument("--resume", action="store_true", help="Reuse locally validated outputs for the same converter fingerprint")
    p.add_argument("--format", choices=("wav","flac","opus"), default="flac")
    p.add_argument("--decoder", default="vgmstream-cli")
    p.add_argument("--ffmpeg", default="ffmpeg")
    p.add_argument("--ffprobe", default="ffprobe")
    args = p.parse_args()
    registry = json.loads(args.allowlist.read_text(encoding="utf-8"))
    report = convert_allowlist(registry, args.input, args.out, args.format, args.convert,
                               args.decoder, args.ffmpeg, args.ffprobe, args.resume)
    counts = {}
    for row in report["entries"]:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    print(json.dumps(counts, sort_keys=True))
    return int(report["status"].endswith("_failed"))

if __name__ == "__main__":
    raise SystemExit(main())
