"""Strict little-endian AKPK and HIRC inventory for modern Wwise banks."""
import struct
from collections import Counter

def chunks(data):
    pos = 0
    result = {}
    while pos < len(data):
        if pos + 8 > len(data):
            raise ValueError("truncated bank header")
        tag, size = struct.unpack_from("<4sI", data, pos)
        pos += 8
        if pos + size > len(data) or tag in result:
            raise ValueError("truncated or duplicate bank chunk")
        result[tag] = memoryview(data)[pos:pos + size]
        pos += size
    return result

def hirc_index(data):
    c = chunks(data)
    head = c.get(b"BKHD")
    if head is None or len(head) < 8:
        raise ValueError("missing BKHD")
    version, bank_id = struct.unpack_from("<II", head)
    result = dict(bank_version=version, bank_id=bank_id, objects=[], event_edges=[])
    hirc = c.get(b"HIRC")
    if hirc is None:
        return result
    if len(hirc) < 4:
        raise ValueError("short HIRC")
    count, = struct.unpack_from("<I", hirc)
    pos = 4
    for _ in range(count):
        if pos + 9 > len(hirc):
            raise ValueError("truncated HIRC record")
        kind, size, oid = struct.unpack_from("<BII", hirc, pos)
        end = pos + 5 + size
        if size < 4 or end > len(hirc):
            raise ValueError("invalid HIRC length")
        result["objects"].append(dict(id=oid, type=kind, offset=pos, size=size))
        body = hirc[pos + 9:end]
        if kind == 4 and version in (128, 135, 145):
            if len(body) >= 1 and len(body) == 1 + 4 * body[0]:
                for (aid,) in struct.iter_unpack("<I", body[1:]):
                    result["event_edges"].append(dict(event_id=oid, action_id=aid))
            else:
                result["objects"][-1]["event_layout"] = "unresolved"
        pos = end
    if pos != len(hirc):
        raise ValueError("HIRC trailing bytes")
    ids = {}
    for obj in result["objects"]:
        ids.setdefault(obj["id"], []).append(obj["type"])
    for edge in result["event_edges"]:
        kinds = ids.get(edge["action_id"], [])
        edge["status"] = ("local_action" if kinds == [3] else
                          "external_or_missing" if not kinds else "ambiguous_or_wrong_type")
    result["type_counts"] = dict(Counter(str(o["type"]) for o in result["objects"]))
    return result

def pck_index(stream):
    """Return native package entries; never scan RIFF signatures or guess IDs."""
    stream.seek(0, 2)
    total = stream.tell()
    stream.seek(0)
    head = stream.read(24)
    if len(head) != 24 or head[:4] != b"AKPK":
        raise ValueError("not AKPK")
    header_size, flag, langs, banks, sounds = struct.unpack_from("<5I", head, 4)
    if flag != 1 or header_size > total - 8 or header_size < 16:
        raise ValueError("unsupported endian or invalid AKPK header")
    remaining = header_size - (16 + langs + banks + sounds)
    if remaining == 4 or remaining > 4:
        raw = stream.read(4)
        if len(raw) != 4:
            raise ValueError("missing external section size")
        externals, = struct.unpack("<I", raw)
        if remaining != 4 + externals:
            raise ValueError("inconsistent AKPK section sizes")
    elif remaining == 0:
        externals = 0
    else:
        raise ValueError("inconsistent AKPK header")
    # Language table is retained by numeric ID; names are not guessed.
    stream.seek(langs, 1)
    entries = []
    seen = set()
    for section, size in (("bank", banks), ("stream", sounds), ("external", externals)):
        if size == 0:
            continue
        if size < 4:
            raise ValueError("short package table")
        raw = stream.read(4)
        if len(raw) != 4:
            raise ValueError("truncated package table")
        count, = struct.unpack("<I", raw)
        if not count:
            if size != 4:
                raise ValueError("empty table with unexpected bytes")
            continue
        width, rem = divmod(size - 4, count)
        if rem or width not in (20, 24):
            raise ValueError("unsupported package entry layout")
        for _ in range(count):
            raw = stream.read(width)
            if len(raw) != width:
                raise ValueError("truncated package entry")
            if width == 20:
                oid, block, length, start, lang = struct.unpack("<IIIII", raw)
            elif section == "external":
                oid, block, length, start, lang = struct.unpack("<QIIII", raw)
            else:
                oid, block, length, start, lang = struct.unpack("<IIQII", raw)
            offset = start * (block or 1)
            key = (section, oid, lang)
            if key in seen or not length or offset < header_size + 8 or offset + length > total:
                raise ValueError("duplicate or out-of-bounds package media")
            seen.add(key)
            entries.append(dict(section=section, media_id=str(oid), language_id=lang,
                                offset=offset, size=length, block_size=block))
    if stream.tell() != header_size + 8:
        raise ValueError("package header boundary mismatch")
    return entries
