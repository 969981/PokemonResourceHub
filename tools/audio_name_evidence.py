"""Local Wwise name evidence and RIFF/WEM header validation."""
import re
import struct

def wwise_id(name):
    h = 2166136261
    for byte in name.encode("ascii").lower():
        h = ((h * 16777619) ^ byte) & 0xffffffff
    return h

def event_name_candidates(data, event_ids):
    """ASCII string scan only, not a full FlatBuffer parser."""
    rows = []
    for match in re.finditer(rb"[\x20-\x7e]{5,}", data):
        name = match.group().decode("ascii")
        if not re.fullmatch(r"(PLAY|STOP|SET|PAUSE|RESUME)_[A-Z0-9_]+", name):
            continue
        oid = wwise_id(name)
        rows.append(dict(name=name, event_id=oid, byte_offset=match.start(),
                         status="hash_matches_event" if oid in event_ids else "unmatched"))
    return rows

def wem_header(stream):
    """Validate RIFF framing without decoding; accept unpadded final odd Wwise chunk."""
    stream.seek(0, 2)
    size = stream.tell()
    stream.seek(0)
    head = stream.read(12)
    if len(head) != 12 or head[:4] != b"RIFF" or head[8:] != b"WAVE":
        raise ValueError("unsupported WEM container")
    declared = struct.unpack_from("<I", head, 4)[0] + 8
    if declared != size:
        raise ValueError("RIFF length mismatch or prefetch fragment")
    chunks = []
    fmt = None
    pos = 12
    while pos < size:
        stream.seek(pos)
        raw = stream.read(8)
        if len(raw) != 8:
            raise ValueError("truncated WEM chunk")
        tag, length = struct.unpack("<4sI", raw)
        end = pos + 8 + length
        if end > size:
            raise ValueError("WEM chunk exceeds file")
        chunks.append(dict(tag=tag.decode("ascii", errors="replace"), size=length))
        if tag == b"fmt ":
            if length < 16 or fmt is not None:
                raise ValueError("invalid fmt chunk")
            codec, channels, rate, avg, align, bits = struct.unpack("<HHIIHH", stream.read(16))
            fmt = dict(format_code=codec, channels=channels, sample_rate=rate,
                       average_bytes_per_second=avg, block_align=align, bits_field=bits)
        pos = end if end == size else end + (length & 1)
    if fmt is None or not any(c["tag"] == "data" and c["size"] for c in chunks):
        raise ValueError("missing fmt or data")
    return dict(size=size, riff_declared_size=declared, chunks=chunks, **fmt,
                status="container_framing_valid_decode_unverified")
