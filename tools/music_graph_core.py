"""Normalized bank-scoped music graph; cross-bank and payload evidence are separate."""
import json
from collections import defaultdict

EXPECTED = {
    "event_action": {3}, "play_target": {2, 5, 6, 7, 9, 10, 11, 12, 13},
    "clip_event": {4}, "segment_track": {11}, "playlist_segment": {10},
    "switch_target": {10, 12, 13}
}

def build_graph(rows):
    banks, objects, edges, reach, media_rows = [], [], [], [], []
    by_scope, local, by_media = defaultdict(list), defaultdict(list), defaultdict(list)
    def scope(row):
        return tuple(row.get(k) for k in ("game", "version", "repository", "revision"))
    for r in rows:
        h = r.get("hirc")
        if h is not None:
            bid = len(banks) + 1
            banks.append(dict(bank_key=bid, bank_id=h["bank_id"], bank_version=h["bank_version"],
                              scope=scope(r), native_path=r["native_path"],
                              source_sha256=r.get("source_sha256"), media_sha256=r.get("media_sha256"),
                              package_media_id=r.get("media_id"), package_offset=r.get("offset"),
                              language_id=r.get("language_id")))
            for o in h["objects"]:
                oid = len(objects) + 1
                obj = dict(object_key=oid, bank_key=bid, object_id=o["id"], object_type=o["type"],
                           offset=o["offset"], size=o["size"])
                objects.append(obj)
                local[bid, o["id"]].append(obj)
                by_scope[scope(r), o["id"]].append(obj)
        if r.get("kind") in ("loose_wem", "embedded_wem", "package_stream", "package_external"):
            try:
                mid = int(r["media_id"])
            except (ValueError, TypeError, KeyError):
                continue
            if not 0 <= mid <= 0xffffffffffffffff:
                continue
            m = dict(media_key=len(media_rows)+1, media_id=str(mid), scope=scope(r),
                     native_path=r["native_path"], kind=r["kind"], language_id=r.get("language_id"),
                     media_sha256=r.get("media_sha256"), status=r["status"],
                     completeness=r.get("completeness", "unverified"))
            media_rows.append(m)
            by_media[scope(r), mid].append(m)
    bank_rows = [r for r in rows if r.get("hirc") is not None]
    outgoing = defaultdict(list)
    for bank, row in zip(banks, bank_rows):
        bid = bank["bank_key"]
        for e in row["hirc"].get("music_graph", {}).get("edges", []):
            edge = dict(e, edge_key=len(edges)+1, bank_key=bid,
                        source_object_key=None, target_object_key=None, media_keys=[])
            src = local[bid, e["source_id"]]
            if len(src) == 1:
                edge["source_object_key"] = src[0]["object_key"]
            if e["target_domain"] == "media":
                candidates = by_media[bank["scope"], e["target_id"]]
                edge["media_keys"] = [m["media_key"] for m in candidates]
                # Presence does not establish complete stream or language selection.
                edge["resolution"] = "inventory_match" if len(candidates)==1 else (
                    "multiple_media_candidates" if candidates else "payload_unverified")
            else:
                expected = EXPECTED.get(e["relation"], set())
                same = local[bid, e["target_id"]]
                if same:
                    pool, resolution = same, "local"
                else:
                    pool, resolution = by_scope[bank["scope"], e["target_id"]], "cross_bank_candidate"
                if len(pool) == 1 and pool[0]["object_type"] in expected:
                    edge["target_object_key"] = pool[0]["object_key"]
                    edge["resolution"] = resolution
                else:
                    edge["resolution"] = "ambiguous_or_wrong_type" if pool else "external_or_missing"
            edges.append(edge)
            if edge["source_object_key"] is not None:
                outgoing[edge["source_object_key"]].append(edge)
    # Traverse object keys, not raw IDs. Cycles are bounded by visited keys.
    for obj in objects:
        if obj["object_type"] != 4:
            continue
        pending, seen, targets = [obj["object_key"]], set(), {}
        while pending:
            key = pending.pop()
            if key in seen:
                continue
            seen.add(key)
            for e in outgoing[key]:
                if e["target_domain"] == "media":
                    k = (e["bank_key"], e["target_id"])
                    targets.setdefault(k, set()).update(e["media_keys"])
                elif e["target_object_key"] is not None:
                    pending.append(e["target_object_key"])
        for (bid, mid), matches in sorted(targets.items()):
            reach.append(dict(event_object_key=obj["object_key"], source_bank_key=bid,
                              media_id=str(mid), media_keys=sorted(matches),
                              status="inventory_candidate" if matches else "payload_unverified"))
    return dict(banks=banks, objects=objects, edges=edges, media=media_rows, reachability=reach)

def write_graph(db, graph):
    """Rebuild normalized tables inside caller transaction."""
    for table in ("music_reachability", "music_edge_media", "music_edge", "music_media",
                  "music_object", "music_bank"):
        db.execute("DROP TABLE IF EXISTS " + table)
    db.execute("""CREATE TABLE music_bank(bank_key INTEGER PRIMARY KEY, bank_id INTEGER,
        native_path TEXT NOT NULL, record_json TEXT NOT NULL)""")
    db.execute("""CREATE TABLE music_object(object_key INTEGER PRIMARY KEY, bank_key INTEGER NOT NULL,
        object_id INTEGER NOT NULL, object_type INTEGER NOT NULL, record_json TEXT NOT NULL)""")
    db.execute("""CREATE TABLE music_media(media_key INTEGER PRIMARY KEY, media_id TEXT NOT NULL,
        native_path TEXT NOT NULL, record_json TEXT NOT NULL)""")
    db.execute("""CREATE TABLE music_edge(edge_key INTEGER PRIMARY KEY, bank_key INTEGER NOT NULL,
        source_object_key INTEGER, target_object_key INTEGER, target_id TEXT NOT NULL,
        relation TEXT NOT NULL, resolution TEXT NOT NULL, record_json TEXT NOT NULL)""")
    db.execute("""CREATE TABLE music_edge_media(edge_key INTEGER NOT NULL, media_key INTEGER NOT NULL,
        PRIMARY KEY(edge_key,media_key))""")
    db.execute("""CREATE TABLE music_reachability(event_object_key INTEGER NOT NULL,
        source_bank_key INTEGER NOT NULL, media_id TEXT NOT NULL, status TEXT NOT NULL,
        record_json TEXT NOT NULL, PRIMARY KEY(event_object_key,source_bank_key,media_id))""")
    def dump(r): return json.dumps(r, ensure_ascii=False, sort_keys=True)
    db.executemany("INSERT INTO music_bank VALUES (?,?,?,?)",
                   [(r["bank_key"],r["bank_id"],r["native_path"],dump(r)) for r in graph["banks"]])
    db.executemany("INSERT INTO music_object VALUES (?,?,?,?,?)",
                   [(r["object_key"],r["bank_key"],r["object_id"],r["object_type"],dump(r)) for r in graph["objects"]])
    db.executemany("INSERT INTO music_media VALUES (?,?,?,?)",
                   [(r["media_key"],r["media_id"],r["native_path"],dump(r)) for r in graph["media"]])
    db.executemany("INSERT INTO music_edge VALUES (?,?,?,?,?,?,?,?)",
                   [(r["edge_key"],r["bank_key"],r["source_object_key"],r["target_object_key"],
                     str(r["target_id"]),r["relation"],r["resolution"],dump(r)) for r in graph["edges"]])
    db.executemany("INSERT INTO music_edge_media VALUES (?,?)",
                   [(r["edge_key"],m) for r in graph["edges"] for m in r["media_keys"]])
    db.executemany("INSERT INTO music_reachability VALUES (?,?,?,?,?)",
                   [(r["event_object_key"],r["source_bank_key"],r["media_id"],r["status"],dump(r))
                    for r in graph["reachability"]])
    db.execute("CREATE INDEX ix_music_object_id ON music_object(bank_key,object_id)")
    db.execute("CREATE INDEX ix_music_edge_source ON music_edge(source_object_key)")
    db.execute("CREATE INDEX ix_music_edge_target ON music_edge(target_object_key)")
    db.execute("CREATE INDEX ix_music_media_id ON music_media(media_id)")
