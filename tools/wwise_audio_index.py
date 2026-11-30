"""Strict little-endian AKPK and HIRC inventory for modern Wwise banks."""
import struct
import math
from collections import Counter
if __package__:
    from .audio_track_parameters import parse_track_node
    from .audio_gain_parameters import state_index, bus_index
else:
    from audio_track_parameters import parse_track_node
    from audio_gain_parameters import state_index, bus_index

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

AUTOMATION_TYPES = {0:"Volume",1:"LPF",2:"HPF",3:"FadeIn",4:"FadeOut"}
CURVE_TYPES = {0:"Log3",1:"Sine",2:"Log1",3:"InvSCurve",4:"Linear",
               5:"SCurve",6:"Exp1",7:"SineRecip",8:"Exp3",9:"Constant"}


def clip_automation(body, pos, count, clip_count):
    """Parse modern AkClipAutomation records, preserving raw float coordinates."""
    if count > (len(body)-pos)//12:
        raise ValueError("automation count exceeds object")
    curves=[]
    for i in range(count):
        if pos+12>len(body):
            raise ValueError("short automation record")
        start=pos
        clip,kind,n=struct.unpack_from("<III",body,pos)
        pos+=12
        if clip>=clip_count or kind not in AUTOMATION_TYPES or n>(len(body)-pos)//12:
            raise ValueError("invalid automation header")
        points=[]
        for _ in range(n):
            x,y,interp=struct.unpack_from("<ffI",body,pos)
            pos+=12
            if not math.isfinite(x) or not math.isfinite(y) or interp not in CURVE_TYPES:
                raise ValueError("invalid automation point")
            points.append(dict(from_raw=x,to_raw=y,interpolation_raw=interp,
                               interpolation=CURVE_TYPES[interp]))
        curves.append(dict(automation_index=i,clip_index=clip,type_raw=kind,
                           type_name=AUTOMATION_TYPES[kind],offset=start,points=points,
                           point_order_nondecreasing=all(a["from_raw"]<=b["from_raw"]
                               for a,b in zip(points,points[1:]))))
    return curves,pos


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
    result = dict(flags=flags, sources=sources, clips=clips, subtrack_count=subtracks,
                  automation_count=automation_count, parsed_prefix_bytes=pos + 4,
                  status="source_playlist_prefix_parsed")
    try:
        curves, stop = clip_automation(body,pos+4,automation_count,len(clips))
        result.update(automation=curves,automation_status="parsed",
                      automation_end_offset=stop,parameter_node_unparsed_bytes=len(body)-stop)
        result["parameter_node"] = parse_track_node(body,stop,version)
    except ValueError as exc:
        result.update(automation=[],automation_status="unresolved",automation_error=str(exc))
    return result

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

def playlist_candidate(body, local_segments):
    """Locate the modern 30-byte preorder playlist suffix; preserve raw modes."""
    candidates = []
    for count in range(1, (len(body) - 5) // 30 + 1):
        start = len(body) - count * 30 - 4
        if struct.unpack_from("<I", body, start)[0] != count:
            continue
        nodes, pending = [], [(-1, 1)]
        for pos in range(start + 4, len(body), 30):
            while pending and pending[-1][1] == 0:
                pending.pop()
            if not pending:
                break
            segment, item, children, mode, loop, low, high, weight, avoid, weighted, shuffle = struct.unpack_from("<IIIIhhhIHBB", body, pos)
            empty_root = count == 1 and segment == 0 and children == 0
            if (children > count or (children and segment != 0)
                    or (not children and not empty_root and segment not in local_segments)
                    or mode not in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 0xffffffff)
                    or weighted > 1 or shuffle > 1):
                break
            parent, remaining = pending[-1]
            pending[-1] = (parent, remaining - 1)
            nodes.append(dict(segment_id=segment, item_id=item, parent_index=parent,
                              child_count=children, mode_raw=mode, loop=loop,
                              loop_min=low, loop_max=high, weight=weight, avoid_repeat=avoid,
                              weighted_raw=weighted, shuffle_raw=shuffle,
                              empty_root_candidate=empty_root))
            if children:
                pending.append((len(nodes) - 1, children))
        if len(nodes) == count and all(rem == 0 for _, rem in pending):
            candidates.append(dict(status="empty_root_candidate" if nodes[0]["empty_root_candidate"]
                                   else "unique_suffix_candidate",
                                   prefix_unparsed_bytes=start, nodes=nodes))
    return candidates[0] if len(candidates) == 1 else dict(status="unresolved", candidate_count=len(candidates))


def switch_candidate(body, local_music_ids):
    """Locate a modern decision tree suffix; do not assume runtime state selection."""
    n = len(body)
    candidates = []
    for start in range(1, n - 21):
        cont = body[start]
        depth, = struct.unpack_from("<I", body, start + 1)
        if cont not in (0, 1, 255) or depth > 32:
            continue
        pos = start + 5 + 5 * depth
        if pos + 5 > n:
            continue
        size, mode = struct.unpack_from("<IB", body, pos)
        if mode > 1 or size < 12 or size % 12 or pos + 5 + size != n:
            continue
        groups = [dict(group_id=struct.unpack_from("<I", body, start + 5 + i * 4)[0],
                       group_type=body[start + 5 + 4 * depth + i]) for i in range(depth)]
        if any(g["group_type"] > 1 for g in groups):
            continue
        count, base = size // 12, pos + 5
        raw = [struct.unpack_from("<IIHH", body, base + 12 * i) for i in range(count)]
        if depth == 0:
            if count == 1 and raw[0][:2] == (0, 1):
                candidates.append(dict(status="zero_depth_root_candidate", prefix_unparsed_bytes=start,
                                       continue_raw=cont, depth=depth, mode_raw=mode, groups=groups,
                                       nodes=[dict(index=0, key=0, raw_target=1,
                                                   weight=raw[0][2], probability=raw[0][3],
                                                   status="sentinel_semantics_unverified")]))
            continue
        visited, nodes, pending = set(), [], [(0, 0, -1)]
        valid = True
        while pending:
            i, level, parent = pending.pop()
            if i >= count or i in visited or level > depth:
                valid = False
                break
            visited.add(i)
            key, target, weight, probability = raw[i]
            child_index, child_count = target & 0xffff, target >> 16
            node = dict(index=i, level=level, parent_index=parent, key=key,
                        raw_target=target, weight=weight, probability=probability)
            if (level == depth or target in local_music_ids or
                    child_index > count or child_count > count):
                node.update(target_id=target, status="local_music_object" if target in local_music_ids
                            else "external_or_unresolved")
            elif not child_count or child_index + child_count > count:
                valid = False
                break
            else:
                node.update(child_index=child_index, child_count=child_count, status="internal")
                pending.extend((k, level + 1, i) for k in range(child_index + child_count - 1,
                                                               child_index - 1, -1))
            nodes.append(node)
        if valid and len(visited) == count:
            candidates.append(dict(status="unique_suffix_candidate", prefix_unparsed_bytes=start,
                                   continue_raw=cont, depth=depth, mode_raw=mode,
                                   groups=groups, nodes=nodes))
    return candidates[0] if len(candidates) == 1 else dict(status="unresolved", candidate_count=len(candidates))

def transition_candidate(body, version, stop, local_music):
    """Find rule suffix using a known container boundary; prefix remains unparsed."""
    candidates = []
    dst_width = 24 if version == 128 else 26
    for start in range(28, stop - 3):
        count, = struct.unpack_from("<I", body, start)
        if not 1 <= count <= (stop - start - 4) // 54:
            continue
        pos, rules = start + 4, []
        for _ in range(count):
            ids = []
            for _ in range(2):
                if pos + 4 > stop:
                    break
                n, = struct.unpack_from("<I", body, pos)
                pos += 4
                if not 1 <= n <= (stop - pos) // 4:
                    break
                ids.append([struct.unpack_from("<I", body, pos + 4*i)[0] for i in range(n)])
                pos += n * 4
            if len(ids) != 2 or pos + 22 + dst_width > stop:
                break
            fade, curve, offset, sync, cue, post = struct.unpack_from("<iIiIIB", body, pos)
            pos += 21
            dfade, dcurve, doffset, dcue, jump = struct.unpack_from("<iIiII", body, pos)
            jump_type = struct.unpack_from("<H", body, pos + 20)[0] if version != 128 else None
            entry, pre, match = struct.unpack_from("<HBB", body, pos + dst_width - 4)
            pos += dst_width
            alloc = body[pos]
            pos += 1
            if (curve > 9 or dcurve > 9 or sync > 9 or entry > 9
                    or any(x not in (0, 1, 255) for x in (post, pre, match, alloc))):
                break
            transition = None
            if alloc:
                if pos + 30 > stop:
                    break
                seg, fi, fic, fio, fo, foc, foo, tpre, tpost = struct.unpack_from("<IiIiiIiBB", body, pos)
                pos += 30
                transition = dict(segment_id=seg, fade_in_ms=fi, fade_in_curve=fic,
                                  fade_in_offset_ms=fio, fade_out_ms=fo, fade_out_curve=foc,
                                  fade_out_offset_ms=foo, pre_entry_raw=tpre, post_exit_raw=tpost)
            rules.append(dict(source_ids=ids[0], destination_ids=ids[1],
                              source=dict(fade_ms=fade, curve=curve, offset_ms=offset,
                                          sync_type=sync, cue_filter=cue, post_exit_raw=post),
                              destination=dict(fade_ms=dfade, curve=dcurve, offset_ms=doffset,
                                               cue_filter=dcue, jump_to_id=jump, jump_type=jump_type,
                                               entry_type=entry, pre_entry_raw=pre, match_cue_raw=match),
                              transition_object=transition))
        if len(rules) == count and pos == stop:
            candidates.append(dict(status="unique_rule_suffix_candidate", rule_offset=start, rules=rules))
    if len(candidates) > 1:
        anchored = []
        for candidate in candidates:
            start = candidate["rule_offset"]
            anchors = []
            for meter in range(1, start - 26):
                grid, offset, tempo, beats, beat, flag, stingers = struct.unpack_from("<ddfBBBI", body, meter)
                if (meter + 27 + 24*stingers != start or
                        not (math.isfinite(grid) and 1 <= grid <= 1e8 and math.isfinite(offset)
                             and abs(offset) <= 1e8 and 1 <= tempo <= 1000 and 1 <= beats <= 32
                             and beat in (1, 2, 4, 8, 16, 32) and flag in (0, 1, 255))):
                    continue
                for child in range(1, meter - 3):
                    count, = struct.unpack_from("<I", body, child)
                    if child + 4 + 4*count != meter:
                        continue
                    if all(struct.unpack_from("<I", body, child + 4 + 4*i)[0] in local_music
                           for i in range(count)):
                        anchors.append(dict(child_offset=child, meter_offset=meter, child_count=count,
                                            stinger_count=stingers))
            if len(anchors) == 1:
                candidate.update(status="anchored_rule_suffix_candidate", anchor=anchors[0])
                anchored.append(candidate)
        if len(anchored) == 1:
            return anchored[0]
    return candidates[0] if len(candidates) == 1 else dict(status="unresolved", candidate_count=len(candidates))


def music_graph(index):
    """Bank-local typed reference graph, not a resolved playback simulation."""
    ids = {}
    for obj in index["objects"]:
        ids.setdefault(obj["id"], []).append(obj["type"])
    edges = []
    def add(source, target, relation, expected, evidence, **extra):
        kinds = ids.get(target, [])
        status = ("local" if len(kinds) == 1 and kinds[0] in expected else
                  "external_or_missing" if not kinds else "ambiguous_or_wrong_type")
        edges.append(dict(source_id=source, target_id=target, target_domain="object",
                          relation=relation, status=status, evidence=evidence, **extra))
    def media(source, target, relation, evidence):
        edges.append(dict(source_id=source, target_id=target, target_domain="media",
                          relation=relation, status="payload_unverified", evidence=evidence))
    for e in index["event_edges"]:
        add(e["event_id"], e["action_id"], "event_action", (3,), "parsed")
    for a in index["action_targets"]:
        if a["action_type"] == 0x0403 and not a["is_bus"]:
            add(a["action_id"], a["target_id"], "play_target", (2,5,6,7,9,10,11,12,13), "parsed")
    for s in index["sound_sources"]:
        if s["media_id"] is not None:
            media(s["sound_id"], s["media_id"], "sound_media", "parsed")
    for t in index["music_tracks"]:
        for s in t.get("sources", []):
            media(t["track_id"], s["media_id"], "track_media", "parsed_prefix")
        for c in t.get("clips", []):
            if c["event_id"]:
                add(t["track_id"], c["event_id"], "clip_event", (4,), "parsed_prefix",
                    play_at_ms=c["play_at_ms"], subtrack_id=c["subtrack_id"])
    for s in index["music_segments"]:
        for child in s.get("children", []):
            add(s["segment_id"], child, "segment_track", (11,), "suffix_candidate")
    for p in index["music_playlists"]:
        for n in p.get("nodes", []):
            if n["segment_id"] and not n["child_count"]:
                add(p["container_id"], n["segment_id"], "playlist_segment", (10,), "suffix_candidate",
                    item_id=n["item_id"])
    for s in index["music_switches"]:
        for n in s.get("nodes", []):
            if "target_id" in n:
                add(s["container_id"], n["target_id"], "switch_target", (10,12,13), "suffix_candidate",
                    tree_node=n["index"])
    return dict(scope="bank_local", playback_simulated=False, edges=edges,
                relation_counts=dict(Counter(e["relation"] for e in edges)),
                status_counts=dict(Counter(e["status"] for e in edges)))

def hirc_index(data):
    c = chunks(data)
    head = c.get(b"BKHD")
    if head is None or len(head) < 8:
        raise ValueError("missing BKHD")
    version, bank_id = struct.unpack_from("<II", head)
    result = dict(bank_version=version, bank_id=bank_id, objects=[], event_edges=[],
                  action_targets=[], sound_sources=[], direct_play_edges=[], music_tracks=[], music_segments=[], music_playlists=[], music_switches=[], music_transitions=[], states=[], buses=[])
    hirc = c.get(b"HIRC")
    if hirc is None:
        return result
    if len(hirc) < 4:
        raise ValueError("short HIRC")
    count, = struct.unpack_from("<I", hirc)
    pos = 4
    segment_bodies = []
    container_bodies = []
    for _ in range(count):
        if pos + 9 > len(hirc):
            raise ValueError("truncated HIRC record")
        kind, size, oid = struct.unpack_from("<BII", hirc, pos)
        end = pos + 5 + size
        if size < 4 or end > len(hirc):
            raise ValueError("invalid HIRC length")
        result["objects"].append(dict(id=oid, type=kind, offset=pos, size=size))
        body = hirc[pos + 9:end]
        if kind == 1 and version in (128, 135, 145):
            try:
                result["states"].append(dict(state_instance_id=oid, **state_index(body, version)))
            except (ValueError, struct.error) as exc:
                result["states"].append(dict(state_instance_id=oid,status="unresolved",error=str(exc)))
        if kind in (8, 18) and version in (128, 135, 145):
            result["buses"].append(dict(bus_id=oid, **bus_index(body,version)))
        if kind in (12, 13) and version in (128, 135, 145):
            container_bodies.append((oid, kind, body))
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
    local_segments = {oid for oid, kinds in ids.items() if kinds == [10]}
    local_music = {oid for oid, kinds in ids.items() if len(kinds) == 1 and kinds[0] in (10, 12, 13)}
    for oid, kind, body in container_bodies:
        if kind == 13:
            candidate = playlist_candidate(body, local_segments)
            result["music_playlists"].append(dict(container_id=oid, **candidate))
        else:
            candidate = switch_candidate(body, local_music)
            result["music_switches"].append(dict(container_id=oid, **candidate))
        if "prefix_unparsed_bytes" in candidate:
            trans = transition_candidate(body, version, candidate["prefix_unparsed_bytes"], local_music)
            result["music_transitions"].append(dict(container_id=oid, **trans))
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
    result["music_graph"] = music_graph(result)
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
