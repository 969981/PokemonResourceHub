"""Bounded, metadata-only inventory of BNK media inside AKPK packages."""
import struct
from collections import Counter
if __package__:
    from .audio_media_evidence import Slice, classify
    from .wwise_audio_index import hirc_index
else:
    from audio_media_evidence import Slice, classify
    from wwise_audio_index import hirc_index


def bank_index(stream):
    """Index little-endian BNK chunks without loading DATA into memory."""
    stream.seek(0, 2)
    size = stream.tell()
    pos, chunks = 0, {}
    while pos < size:
        stream.seek(pos)
        raw = stream.read(min(8, size-pos))
        if len(raw) != 8:
            raise ValueError("truncated bank header")
        tag, length = struct.unpack("<4sI", raw)
        start = pos+8
        if start+length > size:
            raise ValueError("bank chunk exceeds bounds")
        if tag in (b"BKHD", b"DIDX", b"DATA", b"HIRC"):
            if tag in chunks:
                raise ValueError("duplicate bank chunk")
            chunks[tag] = (start, length)
        pos = start+length
    if b"BKHD" not in chunks or chunks[b"BKHD"][1] < 8:
        raise ValueError("missing bank header")
    stream.seek(chunks[b"BKHD"][0])
    version, bank_id = struct.unpack("<II", stream.read(8))
    result = dict(bank_version=version, bank_id=str(bank_id), media=[], hirc_status="absent")
    if b"HIRC" in chunks:
        try:
            if version not in (128, 135, 145):
                raise ValueError("unsupported HIRC version")
            metadata = bytearray()
            for tag in (b"BKHD", b"HIRC"):
                offset, length = chunks[tag]
                if length > 64*1024*1024:
                    raise ValueError("metadata chunk exceeds 64 MiB limit")
                stream.seek(offset)
                metadata.extend(struct.pack("<4sI", tag, length))
                metadata.extend(stream.read(length))
            result["hirc"] = hirc_index(metadata)
            result["hirc_status"] = "indexed"
        except (ValueError, struct.error) as exc:
            result.update(hirc_status="failed", hirc_error=str(exc))
    if b"DIDX" not in chunks and b"DATA" not in chunks:
        return result
    if version not in (128, 135, 145):
        raise ValueError("unsupported bank media layout")
    if b"DIDX" not in chunks or b"DATA" not in chunks:
        raise ValueError("incomplete bank media chunks")
    index, length = chunks[b"DIDX"]
    data, data_size = chunks[b"DATA"]
    if length % 12:
        raise ValueError("invalid DIDX size")
    seen = set()
    for p in range(index, index+length, 12):
        stream.seek(p)
        mid, offset, count = struct.unpack("<III", stream.read(12))
        if mid in seen or count == 0 or offset+count > data_size:
            raise ValueError("invalid DIDX entry")
        seen.add(mid)
        result["media"].append(dict(media_id=str(mid), bank_offset=data+offset, size=count))
    return result


def inventory(paths, package_entries, declared):
    """Keep package and bank scope. ID match is not authorization to select media."""
    wanted = {str(mid) for mid in declared}
    banks = []
    for package, entries in sorted(package_entries.items()):
        with paths[package].open("rb") as stream:
            for e in entries:
                if e["section"] != "bank":
                    continue
                row = dict(package=package, package_bank_id=e["media_id"],
                           language_id=e["language_id"], offset=e["offset"], size=e["size"])
                banks.append(row)
                try:
                    indexed = bank_index(Slice(stream, e["offset"], e["size"]))
                    row.update(bank_id=indexed["bank_id"], bank_version=indexed["bank_version"],
                               media_count=len(indexed["media"]), media=[], hirc_status=indexed["hirc_status"],
                               media_ids=[m["media_id"] for m in indexed["media"]])
                    if "hirc" in indexed:
                        row["hirc"] = indexed["hirc"]
                    if "hirc_error" in indexed:
                        row["hirc_error"] = indexed["hirc_error"]
                    row["bank_id_matches_package"] = row["bank_id"] == str(e["media_id"])
                    for m in indexed["media"]:
                        if m["media_id"] not in wanted:
                            continue
                        absolute = e["offset"]+m["bank_offset"]
                        evidence = classify(Slice(stream, absolute, m["size"]))
                        row["media"].append(dict(m, package_offset=absolute, **{
                            k:v for k,v in evidence.items() if k != "size"}))
                    row["status"] = "indexed"
                except (ValueError, OSError, struct.error) as exc:
                    row.update(status="bank_failed", error=str(exc), media=[])
    return dict(banks=banks, bank_status_counts=dict(Counter(b["status"] for b in banks)),
                matched_media_count=sum(len(b["media"]) for b in banks),
                scope="metadata candidates only; not selected for conversion")
