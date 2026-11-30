"""Conservative local-only media completeness and byte identity evidence."""
import hashlib
import io
import struct
from collections import defaultdict
if __package__:
    from .audio_name_evidence import wem_header
    from .import_audio_local import bank_media
else:
    from audio_name_evidence import wem_header
    from import_audio_local import bank_media


class Slice:
    """Read/seek bounded to one package entry, never into an adjacent entry."""
    def __init__(self, stream, offset, size):
        if offset < 0 or size <= 0:
            raise ValueError("invalid media bounds")
        stream.seek(0, 2)
        if offset + size > stream.tell():
            raise ValueError("media exceeds package")
        self.stream, self.offset, self.size, self.pos = stream, offset, size, 0

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        base = {0: 0, 1: self.pos, 2: self.size}[whence]
        pos = base + offset
        if not 0 <= pos <= self.size:
            raise ValueError("seek outside media")
        self.pos = pos
        return pos

    def read(self, n=-1):
        n = self.size - self.pos if n < 0 else min(n, self.size - self.pos)
        self.stream.seek(self.offset + self.pos)
        block = self.stream.read(n)
        if len(block) != n:
            raise ValueError("short media read")
        self.pos += n
        return block


def classify(stream):
    """RIFF framing evidence only, never proof of a complete runtime music cue."""
    stream.seek(0, 2)
    size = stream.tell()
    stream.seek(0)
    digest = hashlib.sha256()
    while block := stream.read(1024 * 1024):
        digest.update(block)
    stream.seek(0)
    head = stream.read(12)
    row = dict(size=size, media_sha256=digest.hexdigest(),
               completeness="unsupported_or_invalid")
    if len(head) != 12 or head[:4] != b"RIFF" or head[8:] != b"WAVE":
        return row
    declared = struct.unpack_from("<I", head, 4)[0] + 8
    row["riff_declared_size"] = declared
    if declared > size:
        row["completeness"] = "truncated_riff_prefetch_possible"
        return row
    try:
        row["wem_header"] = wem_header(stream)
    except ValueError as exc:
        row["error"] = str(exc)
    else:
        row["completeness"] = "full_riff_candidate"
    return row


def identity(rows):
    """Do not resolve unequal, truncated or unsupported candidates by order."""
    if not rows:
        return "missing"
    if any(r["completeness"] != "full_riff_candidate" for r in rows):
        return "incomplete_or_unverified_candidates"
    if len(rows) == 1:
        return "unique_full_riff_candidate"
    if len({r["media_sha256"] for r in rows}) == 1:
        return "identical_full_riff_candidates"
    return "distinct_full_riff_candidates"


def audit_evidence(bank_data, rows, paths):
    """Keep every original association; deduplication is metadata, not deletion."""
    wanted = {int(r["media_id"]) for r in rows}
    embedded = defaultdict(list)
    for mid, payload in bank_media(bank_data):
        if mid in wanted:
            embedded[mid].append(dict(origin="bank_didx_data", **classify(io.BytesIO(payload))))
    groups = defaultdict(list)
    for row in rows:
        candidates = list(embedded[int(row["media_id"])])
        for e in row["candidates"]:
            with paths[e["package"]].open("rb") as stream:
                record = classify(Slice(stream, e["offset"], e["size"]))
            candidates.append(dict(origin="package_stream", package=e["package"],
                                   offset=e["offset"], language_id=e["language_id"], **record))
        row["payload_evidence"] = candidates
        row["payload_identity"] = identity(candidates)
        for i, candidate in enumerate(candidates):
            if candidate["completeness"] == "full_riff_candidate":
                groups[candidate["media_sha256"]].append(dict(media_id=row["media_id"], candidate_index=i))
    return dict(full_riff_candidate_count=sum(map(len, groups.values())),
                unique_full_riff_hashes=len(groups),
                identical_hash_groups=[dict(media_sha256=k, associations=v)
                                       for k,v in sorted(groups.items()) if len(v)>1])
