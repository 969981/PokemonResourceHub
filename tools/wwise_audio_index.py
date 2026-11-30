"""Strict little-endian AKPK and HIRC inventory for modern Wwise banks."""
import struct
import math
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

def music_track_index(body, version):
    """Parse only versioned source/playlist prefix, not the entire HIRC object."""
    if version not in (128, 135, 145):
        raise ValueError("unsupported music track version")
    if len(body) < 9:
        raise ValueError("short music track prefix")
    flags = body[0]
    count, = struct.unpack_from("<I", body, 1)
    pos = 5
    if count > (len(body) - pos) // 14:
        raise ValueError("music source count exceeds object")
    sources = []
    for _ in range(count):
        plugin, stream, source, mem, bits = struct.unpack_from("<IBIIB", body, pos)
        pos += 14
        if plugin & 15 != 1 or stream not in (0, 1, 2):
            raise ValueError("unsupported music source plugin or storage mode")
        sources.append(dict(plugin_id=plugin, stream_type=stream, source_id=source,
                            media_id=source, in_memory_media_size=mem, source_bits=bits))
    if pos + 4 > len(body):
        raise ValueError("missing music playlist count")
    count, = struct.unpack_from("<I", body, pos)
    pos += 4
    width = 40 if version == 128 else 44
    if count > (len(body) - pos) // width:
        raise ValueError("music playlist count exceeds object")
    clips = []
    source_ids = {s["source_id"] for s in sources}
    for _ in range(count):
        track_id, source_id = struct.unpack_from("<II", body, pos)
        event_id = None if version == 128 else struct.unpack_from("<I", body, pos + 8)[0]
        play, begin, end, duration = struct.unpack_from("<4d", body, pos + width - 32)
        if not all(math.isfinite(x) for x in (play, begin, end, duration)):
            raise ValueError("nonfinite music timeline value")
        status = ("local_source" if source_id in source_ids and source_id != 0 else
                  "event_reference" if not source_id and event_id else "unresolved")
        clips.append(dict(subtrack_id=track_id, source_id=source_id, event_id=event_id,
                          play_at_ms=play, begin_trim_ms=begin, end_trim_ms=end,
                          source_duration_ms=duration, status=status))
        pos += width
    subtracks = None
    if count:
        if pos + 4 > len(body):
            raise ValueError("missing subtrack count")
        subtracks, = struct.unpack_from("<I", body, pos)
        pos += 4
    if pos + 4 > len(body):
        raise ValueError("missing clip automation count")
    automation_count, = struct.unpack_from("<I", body, pos)
    return dict(flags=flags, sources=sources, clips=clips, subtrack_count=subtracks,
                automation_count=automation_count, parsed_prefix_bytes=pos + 4,
                status="source_playlist_prefix_parsed")

def music_segment_candidate(body, version, local_tracks):
    """Locate a unique bounded music-node suffix; the preceding node is not parsed."""
    if version not in (128, 135, 145):
        raise ValueError("unsupported segment version")
    candidates = []
    n = len(body)
    for start in range(1, n - 42):
        count, = struct.unpack_from("<I", body, start)
        pos = start + 4
        if count > (n - pos - 39) // 4:
            continue
        children = [struct.unpack_from("<I", body, pos + 4 * i)[0] for i in range(count)]
        if len(set(children)) != count or any(x not in local_tracks for x in children):
            continue
        pos += 4 * count
        grid, offset, tempo, beats, beat, flag = struct.unpack_from("<ddfBBB", body, pos)
        if not (math.isfinite(grid) and 1 <= grid <= 1e8 and math.isfinite(offset)
                and abs(offset) <= 1e8 and math.isfinite(tempo) and 1 <= tempo <= 1000
                and 1 <= beats <= 32 and beat in (1, 2, 4, 8, 16, 32)
                and flag in (0, 1, 255)):
            continue
        pos += 23
        stinger_count, = struct.unpack_from("<I", body, pos)
        pos += 4
        if stinger_count > (n - pos - 12) // 24:
            continue
        stingers = []
        for _ in range(stinger_count):
            trigger, segment, sync, cue, delay, look = struct.unpack_from("<IIIIiI", body, pos)
            stingers.append(dict(trigger_id=trigger, segment_id=segment, sync_type=sync,
                                 cue_filter_hash=cue, dont_repeat_ms=delay, lookahead=look))
            pos += 24
        duration, count = struct.unpack_from("<dI", body, pos)
        pos += 12
        if not math.isfinite(duration) or not 0 <= duration <= 86400000 or not 2 <= count <= (n - pos) // 13:
            continue
        markers = []
        for _ in range(count):
            if pos + 12 > n:
                break
            marker, time = struct.unpack_from("<Id", body, pos)
            pos += 12
            if not math.isfinite(time) or not -1e6 <= time <= duration + 1e6:
                break
            if version <= 136:
                if pos + 4 > n:
                    break
                length, = struct.unpack_from("<I", body, pos)
                pos += 4
                if length > n - pos:
                    break
                raw = bytes(body[pos:pos + length])
                pos += length
            else:
                end = pos
                while end < n and body[end]:
                    end += 1
                if end == n:
                    break
                raw = bytes(body[pos:end])
                pos = end + 1
            markers.append(dict(marker_id=marker, position_ms=time, name_bytes_hex=raw.hex()))
        if (pos != n or len(markers) != count or markers[0]["marker_id"] != 0x0298DF12
                or markers[-1]["marker_id"] != 0x5BBBD648
                or markers[0]["position_ms"] > markers[-1]["position_ms"]
                or markers[-1]["position_ms"] > duration + 0.01):
            continue
        candidates.append(dict(status="unique_suffix_candidate", prefix_unparsed_bytes=start,
                               children=children, grid_period_ms=grid, grid_offset_ms=offset,
                               tempo_bpm=tempo, beats_per_bar=beats, beat_value=beat,
                               meter_override_raw=flag, stingers=stingers, duration_ms=duration,
                               markers=markers, entry_ms=markers[0]["position_ms"],
                               exit_ms=markers[-1]["position_ms"]))
    if len(candidates) != 1:
        return dict(status="unresolved", candidate_count=len(candidates))
    return candidates[0]

def hirc_index(data):
    c = chunks(data)
    head = c.get(b"BKHD")
    if head is None or len(head) < 8:
        raise ValueError("missing BKHD")
    version, bank_id = struct.unpack_from("<II", head)
    result = dict(bank_version=version, bank_id=bank_id, objects=[], event_edges=[],
                  action_targets=[], sound_sources=[], direct_play_edges=[], music_tracks=[], music_segments=[])
    hirc = c.get(b"HIRC")
    if hirc is None:
        return result
    if len(hirc) < 4:
        raise ValueError("short HIRC")
    count, = struct.unpack_from("<I", hirc)
    pos = 4
    segment_bodies = []
    for _ in range(count):
        if pos + 9 > len(hirc):
            raise ValueError("truncated HIRC record")
        kind, size, oid = struct.unpack_from("<BII", hirc, pos)
        end = pos + 5 + size
        if size < 4 or end > len(hirc):
            raise ValueError("invalid HIRC length")
        result["objects"].append(dict(id=oid, type=kind, offset=pos, size=size))
        body = hirc[pos + 9:end]
        if kind == 10 and version in (128, 135, 145):
            segment_bodies.append((oid, body))
        if kind == 11 and version in (128, 135, 145):
            try:
                result["music_tracks"].append(dict(track_id=oid, **music_track_index(body, version)))
            except (ValueError, struct.error) as e:
                result["music_tracks"].append(dict(track_id=oid, status="unresolved", error=str(e)))
        if kind == 3 and version in (128, 135, 145):
            if len(body) >= 7:
                action_type, target, flags = struct.unpack_from("<HIB", body)
                result["action_targets"].append(dict(
                    action_id=oid, action_type=action_type, target_id=target,
                    target_flags=flags, is_bus=bool(flags & 1)))
            else:
                result["objects"][-1]["action_layout"] = "unresolved"
        if kind == 2 and version in (128, 135, 145):
            if len(body) >= 14:
                plugin, stream_type, source_id, memory_size, source_bits = struct.unpack_from("<IBIIB", body)
                result["sound_sources"].append(dict(
                    sound_id=oid, plugin_id=plugin, stream_type=stream_type,
                    source_id=source_id, in_memory_media_size=memory_size,
                    source_bits=source_bits, media_id=source_id if
                    plugin & 15 == 1 and stream_type in (0, 1, 2) else None))
            else:
                result["objects"][-1]["sound_layout"] = "unresolved"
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
    local_tracks = {oid for oid, kinds in ids.items() if kinds == [11]}
    for oid, body in segment_bodies:
        result["music_segments"].append(dict(segment_id=oid, **music_segment_candidate(body, version, local_tracks)))
    for edge in result["event_edges"]:
        kinds = ids.get(edge["action_id"], [])
        edge["status"] = ("local_action" if kinds == [3] else
                          "external_or_missing" if not kinds else "ambiguous_or_wrong_type")
    for action in result["action_targets"]:
        kinds = ids.get(action["target_id"], [])
        action["target_status"] = ("local_object" if len(kinds) == 1 else
                                   "external_or_missing" if not kinds else "ambiguous")
        action["target_type"] = kinds[0] if len(kinds) == 1 else None
    actions = {a["action_id"]: a for a in result["action_targets"]
               if ids.get(a["action_id"]) == [3]}
    sounds = {s["sound_id"]: s for s in result["sound_sources"]
              if ids.get(s["sound_id"]) == [2]}
    for edge in result["event_edges"]:
        action = actions.get(edge["action_id"])
        if not action or action["action_type"] != 0x0403 or action["is_bus"]:
            continue
        sound = sounds.get(action["target_id"])
        if sound and sound["media_id"] is not None:
            result["direct_play_edges"].append(dict(
                event_id=edge["event_id"], action_id=action["action_id"],
                sound_id=sound["sound_id"], media_id=sound["media_id"],
                stream_type=sound["stream_type"],
                status="direct_reference_media_presence_unverified"))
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
