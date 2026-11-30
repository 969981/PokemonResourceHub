"""Local audio inventory and conversion. No network or publishing."""
import argparse
from contextlib import closing
import hashlib
import json
import re
import sqlite3
import struct
import subprocess
import tempfile
from pathlib import Path

if __package__:
    from .wwise_audio_index import pck_index, hirc_index
    from .audio_split_archive import split_groups, recover
    from .music_graph_core import build_graph, write_graph
    from .audio_name_evidence import wem_header
    from .audio_pcm_validation import verify_transcode
else:
    from wwise_audio_index import pck_index, hirc_index
    from audio_split_archive import split_groups, recover
    from music_graph_core import build_graph, write_graph
    from audio_name_evidence import wem_header
    from audio_pcm_validation import verify_transcode

ROOT = Path(__file__).resolve().parents[1]

def sha256(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def bank_media(data):
    """Little-endian Wwise DIDX/DATA only; reject malformed banks."""
    chunks = {}
    pos = 0
    while pos < len(data):
        if len(data) - pos < 8:
            raise ValueError("truncated chunk header")
        tag, size = struct.unpack_from("<4sI", data, pos)
        pos += 8
        if size > len(data) - pos:
            raise ValueError("truncated chunk payload")
        if tag in (b"DIDX", b"DATA"):
            if tag in chunks:
                raise ValueError("duplicate media chunk")
            chunks[tag] = memoryview(data)[pos:pos + size]
        pos += size
    if b"DIDX" not in chunks and b"DATA" not in chunks:
        return
    if b"DIDX" not in chunks or b"DATA" not in chunks:
        raise ValueError("incomplete media chunks")
    idx, payload = chunks[b"DIDX"], chunks[b"DATA"]
    if len(idx) % 12:
        raise ValueError("invalid DIDX size")
    seen = set()
    for media_id, offset, size in struct.iter_unpack("<III", idx):
        if media_id in seen or not size or offset + size > len(payload):
            raise ValueError("invalid DIDX entry")
        seen.add(media_id)
        yield media_id, bytes(payload[offset:offset + size])

def command(args):
    p = subprocess.run([str(a) for a in args], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise RuntimeError(f"exit {p.returncode}: {p.stderr[-1500:]}")
    return p.stdout

def metadata(text):
    result = {}
    for key, label in (("sample_rate", "sample rate"),
                       ("channels", "channels"),
                       ("samples", "stream total samples"),
                       ("loop_start", "loop start"), ("loop_end", "loop end")):
        m = re.search(r"(?im)^\s*" + label + r"\s*:\s*(\d+)", text)
        result[key] = int(m.group(1)) if m else None
    return result

def loop_evidence(row, pcm):
    start, end = row.get("loop_start"), row.get("loop_end")
    if start is None and end is None:
        return dict(status="not_reported", unit="source_pcm_samples")
    if start is None or end is None or not 0 <= start < end <= pcm["samples"]:
        raise ValueError("invalid or incomplete decoder loop bounds")
    return dict(status="bounds_valid", unit="source_pcm_samples", start=start, end=end,
                sample_rate=pcm["sample_rate"], end_exclusive=True,
                preservation="manifest_only")

def verify_loop_tags(path, evidence, ffprobe):
    raw = command([ffprobe, "-v", "error", "-show_entries", "format_tags",
                   "-of", "json", path])
    tags = {k.upper(): str(v) for k, v in json.loads(raw).get("format", {}).get("tags", {}).items()}
    expected = {"LOOPSTART": str(evidence["start"]), "LOOPEND": str(evidence["end"]),
                "LOOPLENGTH": str(evidence["end"] - evidence["start"])}
    if any(tags.get(k) != v for k, v in expected.items()):
        raise ValueError("FLAC loop tag roundtrip mismatch")
    return expected

def decode(path, row, out, decoder, ffmpeg, fmt, ffprobe="ffprobe"):
    try:
        raw = command([decoder, "-m", path])
        row.update(metadata(raw))
        row["decoder_metadata"] = raw
        target = out / "decoded" / (row["media_sha256"] + "." + fmt)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out) as td:
            wav = Path(td) / "decoded.wav"
            command([decoder, "-i", "-o", wav, path])
            if not wav.is_file() or wav.stat().st_size <= 44:
                raise ValueError("empty decoded WAV")
            if fmt == "wav":
                candidate = wav
            else:
                tmp = Path(td) / ("decoded." + fmt)
                codec = "flac" if fmt == "flac" else "libopus"
                args = [ffmpeg, "-nostdin", "-v", "error", "-y", "-i", wav, "-c:a", codec]
                if fmt == "flac" and row.get("loop_start") is not None and row.get("loop_end") is not None:
                    start, end = row["loop_start"], row["loop_end"]
                    args += ["-metadata", f"LOOPSTART={start}", "-metadata", f"LOOPEND={end}",
                             "-metadata", f"LOOPLENGTH={end-start}"]
                command(args + [tmp])
                if not tmp.is_file() or tmp.stat().st_size == 0:
                    raise ValueError("empty transcode")
                candidate = tmp
            validation = verify_transcode(wav, candidate, fmt, ffmpeg, ffprobe)
            pcm = validation["decoder_pcm"]
            for key in ("channels", "sample_rate", "samples"):
                if row.get(key) is not None and row[key] != pcm[key]:
                    raise ValueError("decoder metadata mismatch: " + key)
            evidence = loop_evidence(row, pcm)
            if fmt == "flac" and evidence["status"] == "bounds_valid":
                evidence["tags"] = verify_loop_tags(candidate, evidence, ffprobe)
                evidence["preservation"] = "manifest_and_verified_flac_tags"
            row["loop_evidence"] = evidence
            row["pcm_validation"] = validation
            candidate.replace(target)
        row.update(status="decoded", output=target.relative_to(out).as_posix(),
                   output_sha256=sha256(target), output_format=fmt)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
        row.update(status="decode_failed", error=str(e))

def scan(source, source_root, out, convert=False, decoder="vgmstream-cli",
         ffmpeg="ffmpeg", fmt="flac", unpack=False, sevenzip="7z", ffprobe="ffprobe"):
    source_root, out = source_root.resolve(), out.resolve()
    if not source_root.is_dir():
        raise ValueError("input directory does not exist")
    if out == source_root or source_root in out.parents or out in source_root.parents:
        raise ValueError("input and output must be separate directory trees")
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    def process(path, base, ext):
        if ext == ".wem":
            row = dict(base, media_id=path.stem, media_sha256=base["source_sha256"],
                       status="inventoried", kind="loose_wem")
            try:
                with path.open("rb") as stream:
                    row["wem_header"] = wem_header(stream)
            except (ValueError, OSError) as e:
                row["wem_header"] = dict(status="unresolved", error=str(e))
            if convert:
                decode(path, row, out, decoder, ffmpeg, fmt, ffprobe)
            rows.append(row)
        elif ext == ".bnk":
            try:
                data = path.read_bytes()
                items = list(bank_media(data))
                index = hirc_index(data)
                rows.append(dict(base, kind="bank", status="bank_indexed",
                                 embedded_count=len(items), hirc=index))
                for media_id, data in items:
                    digest = hashlib.sha256(data).hexdigest()
                    row = dict(base, media_id=str(media_id), media_sha256=digest,
                               kind="embedded_wem", status="inventoried",
                               completeness="unknown_prefetch_possible")
                    if convert:
                        with tempfile.TemporaryDirectory(dir=out) as td:
                            wem = Path(td) / (str(media_id) + ".wem")
                            wem.write_bytes(data)
                            decode(wem, row, out, decoder, ffmpeg, fmt, ffprobe)
                    rows.append(row)
            except (OSError, ValueError) as e:
                rows.append(dict(base, kind="bank", status="bank_failed", error=str(e)))
        elif ext == ".pck":
            try:
                with path.open("rb") as stream:
                    entries = pck_index(stream)
                    rows.append(dict(base, kind="package", status="package_indexed",
                                     entry_count=len(entries)))
                    for entry in entries:
                        stream.seek(entry["offset"])
                        row = dict(base, **entry, kind="package_" + entry["section"],
                                   status="inventoried")
                        # Stream to a temporary file, preserving package lineage.
                        with tempfile.TemporaryDirectory(dir=out) as td:
                            suffix = ".bnk" if entry["section"] == "bank" else ".wem"
                            media = Path(td) / (entry["media_id"] + suffix)
                            digest = hashlib.sha256()
                            left = entry["size"]
                            with media.open("wb") as f:
                                while left:
                                    block = stream.read(min(left, 1024 * 1024))
                                    if not block:
                                        raise ValueError("short package payload")
                                    digest.update(block)
                                    f.write(block)
                                    left -= len(block)
                            row["media_sha256"] = digest.hexdigest()
                            if entry["section"] == "bank":
                                row["hirc"] = hirc_index(media.read_bytes())
                            elif convert:
                                decode(media, row, out, decoder, ffmpeg, fmt, ffprobe)
                        rows.append(row)
            except (OSError, ValueError) as e:
                rows.append(dict(base, kind="package", status="package_failed", error=str(e)))
    paths = sorted(p for p in source_root.rglob("*")
                   if p.is_file() and not p.is_symlink())
    def provenance(path):
        return dict(game=source["game"], version=source["version"],
                    repository=source["repository"], revision=source["revision"],
                    native_path=source["path"] + "/" + path.relative_to(source_root).as_posix(),
                    source_sha256=sha256(path), category="unknown",
                    evidence="local_bytes_revision_declared")
    groups = split_groups(paths)
    volume_paths = {p for parts in groups.values() for _, p in parts}
    for path in paths:
        if path in volume_paths:
            continue
        if path.suffix.lower() in (".wem", ".bnk", ".pck"):
            process(path, provenance(path), path.suffix.lower())
    for logical, parts in groups.items():
        lineage = []
        for number, path in parts:
            row = dict(provenance(path), kind="archive_part",
                       status="archive_part_indexed" if unpack else "external_unpack_required",
                       volume=number, size=path.stat().st_size)
            rows.append(row)
            lineage.append(dict(volume=number, native_path=row["native_path"],
                                sha256=row["source_sha256"], size=row["size"]))
        if not unpack:
            continue
        base = dict(game=source["game"], version=source["version"],
                    repository=source["repository"], revision=source["revision"],
                    native_path=source["path"] + "/" + logical.relative_to(source_root).as_posix(),
                    category="unknown", evidence="reconstructed_from_local_archive_volumes",
                    archive_parts=lineage)
        try:
            if logical.exists():
                raise ValueError("both restored file and split archive present; remove ambiguity")
            with tempfile.TemporaryDirectory(dir=out) as td:
                target = Path(td) / logical.name
                restored = recover(parts, logical.name, target, sevenzip)
                base.update(source_sha256=sha256(target), archive_member=restored["member"],
                            restored_size=restored["size"])
                rows.append(dict(base, kind="archive", status="archive_restored"))
                process(target, base, logical.suffix.lower())
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
            rows.append(dict(base, kind="archive", status="archive_failed", error=str(e)))
    graph = build_graph(rows)
    (out / "music_graph.json").write_text(
        json.dumps({"schema_version": 1, **graph}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    (out / "audio_manifest.json").write_text(
        json.dumps({"schema_version": 1, "source": source, "entries": rows},
                   indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    with closing(sqlite3.connect(out / "audio_resources.sqlite")) as db, db:
        db.execute("DROP TABLE IF EXISTS audio_entry")
        db.execute("""CREATE TABLE audio_entry (
            game TEXT NOT NULL, native_path TEXT NOT NULL, media_id TEXT,
            kind TEXT NOT NULL, status TEXT NOT NULL, media_sha256 TEXT,
            record_json TEXT NOT NULL)""")
        db.executemany("INSERT INTO audio_entry VALUES (?,?,?,?,?,?,?)",
                       [(r["game"], r["native_path"], r.get("media_id"),
                         r["kind"], r["status"], r.get("media_sha256"),
                         json.dumps(r, ensure_ascii=False)) for r in rows])
        db.execute("CREATE INDEX ix_audio_game_path ON audio_entry(game,native_path)")
        db.execute("CREATE INDEX ix_audio_media_hash ON audio_entry(media_sha256)")
        write_graph(db, graph)
    return rows

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", required=True)
    parser.add_argument("--input", required=True, type=Path,
                        help="Local source subtree matching catalog path")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--convert", action="store_true")
    parser.add_argument("--unpack", action="store_true", help="Recover split .7z packages locally")
    parser.add_argument("--sevenzip", default="7z")
    parser.add_argument("--decoder", default="vgmstream-cli")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--format", choices=("wav", "flac", "opus"), default="flac")
    args = parser.parse_args()
    sources = json.loads((ROOT / "catalog/audio_sources.json").read_text(
        encoding="utf-8"))["sources"]
    source = next((s for s in sources if s["game"] == args.game), None)
    if not source or source["game"] == "POKOPIA":
        parser.error("unsupported or unidentified source")
    rows = scan(source, args.input, args.out, args.convert, args.decoder,
                args.ffmpeg, args.format, args.unpack, args.sevenzip, args.ffprobe)
    counts = {}
    for row in rows:
        status = row["status"]
        counts[status] = counts.get(status, 0) + 1
    print(json.dumps(counts, sort_keys=True))
    return int(not rows or any(r["status"].endswith("_failed") for r in rows))

if __name__ == "__main__":
    raise SystemExit(main())
