import io
import struct
import tempfile
import unittest
from pathlib import Path
from tools.wwise_audio_index import pck_index, hirc_index, music_track_index, music_segment_candidate, playlist_candidate, switch_candidate, transition_candidate
from tools.import_audio_local import scan

def chunk(tag, body):
    return tag + struct.pack("<I", len(body)) + body

def record(kind, oid, body):
    return struct.pack("<BII", kind, 4 + len(body), oid) + body

def package():
    # 28-byte fixed header, 4-byte language table, 4-byte bank table,
    # 24-byte stream table, 4-byte external table, 3-byte payload.
    header = b"AKPK" + struct.pack("<6I", 56, 1, 4, 4, 24, 4)
    tables = struct.pack("<III", 0, 0, 1) + struct.pack("<IIIII", 42, 1, 3, 64, 0) + struct.pack("<I", 0)
    return header + tables + b"wem"

class WwiseIndexTests(unittest.TestCase):
    def test_package(self):
        rows = pck_index(io.BytesIO(package()))
        self.assertEqual(rows, [dict(section="stream", media_id="42", language_id=0, offset=64, size=3, block_size=1)])

    def test_empty_package(self):
        data = struct.pack("<14I", 1263553345, 48, 1, 16, 4, 4, 4, 1, 12, 0, 7890547, 0, 0, 0)
        self.assertEqual(pck_index(io.BytesIO(data)), [])

    def test_truncated_package(self):
        with self.assertRaises(ValueError):
            pck_index(io.BytesIO(package()[:-1]))

    def test_hirc(self):
        data = chunk(b"BKHD", struct.pack("<II", 145, 100)) + chunk(b"HIRC", struct.pack("<I", 2) + record(4, 99, struct.pack("<BI", 1, 42)) + record(3, 42, b""))
        idx = hirc_index(data)
        self.assertEqual(idx["event_edges"], [dict(event_id=99, action_id=42, status="local_action")])
        self.assertEqual(idx["type_counts"], {"4": 1, "3": 1})
        with self.assertRaises(ValueError):
            hirc_index(data[:-1])

    def test_package_scan(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp = root / "input"
            inp.mkdir()
            (inp / "Stream.pck").write_bytes(package())
            rows = scan(dict(game="TEST", version="0", repository="local", revision="fixture", path="sound"), inp, root / "out")
            self.assertEqual([r["status"] for r in rows], ["package_indexed", "inventoried"])
            self.assertEqual(rows[1]["native_path"], "sound/Stream.pck")
            self.assertEqual(rows[1]["offset"], 64)
            self.assertEqual(len(rows[1]["media_sha256"]), 64)

    def test_direct_play_mapping(self):
        data = chunk(b"BKHD", struct.pack("<II", 145, 100)) + chunk(
            b"HIRC", struct.pack("<I", 5)
            + record(4, 99, struct.pack("<BII", 2, 42, 43))
            + record(3, 42, struct.pack("<HIB", 0x0403, 55, 0))
            + record(3, 43, struct.pack("<HIB", 0x0103, 55, 0))
            + record(2, 55, struct.pack("<IBIIB", 0x40001, 2, 1234, 20, 0))
            + record(3, 44, struct.pack("<HIB", 0x0403, 55, 1)))
        idx = hirc_index(data)
        self.assertEqual(len(idx["action_targets"]), 3)
        self.assertEqual(len(idx["sound_sources"]), 1)
        self.assertEqual(idx["direct_play_edges"], [dict(
            event_id=99, action_id=42, sound_id=55, media_id=1234,
            stream_type=2, status="direct_reference_media_presence_unverified")])
        self.assertEqual(idx["action_targets"][0]["target_type"], 2)

    def test_source_plugin_not_media(self):
        data = chunk(b"BKHD", struct.pack("<II", 145, 100)) + chunk(
            b"HIRC", struct.pack("<I", 1) +
            record(2, 55, struct.pack("<IBIIB", 0x40002, 2, 1234, 20, 0)))
        self.assertIsNone(hirc_index(data)["sound_sources"][0]["media_id"])

    def test_unknown_version_no_guess(self):
        data = chunk(b"BKHD", struct.pack("<II", 999, 100)) + chunk(
            b"HIRC", struct.pack("<I", 1) +
            record(2, 55, struct.pack("<IBIIB", 0x40001, 2, 1234, 20, 0)))
        self.assertEqual(hirc_index(data)["sound_sources"], [])

    def test_music_track_v128(self):
        source = struct.pack("<IBIIB", 0x110001, 2, 123, 100, 0)
        clip = struct.pack("<II4d", 0, 123, -10., 10., -5., 1000.)
        body = struct.pack("<BI", 0, 1) + source + struct.pack("<I", 1) + clip + struct.pack("<II", 1, 0)
        idx = music_track_index(body, 128)
        self.assertEqual(idx["sources"][0]["media_id"], 123)
        self.assertEqual(idx["clips"][0]["play_at_ms"], -10.)
        self.assertEqual(idx["clips"][0]["end_trim_ms"], -5.)
        self.assertEqual(idx["clips"][0]["status"], "local_source")
        self.assertIsNone(idx["clips"][0]["event_id"])

    def test_music_track_event_and_two_sources(self):
        sources = b"".join(struct.pack("<IBIIB", 0x20001, stream, sid, 100, 0)
                           for sid, stream in [(123, 2), (456, 1)])
        clips = struct.pack("<III4d", 0, 456, 0, 0., 0., 0., 100.) + struct.pack(
            "<III4d", 0, 0, 999, 90., 0., 0., 0.)
        body = struct.pack("<BI", 0, 2) + sources + struct.pack("<I", 2) + clips + struct.pack("<II", 1, 0)
        idx = music_track_index(body, 145)
        self.assertEqual([s["media_id"] for s in idx["sources"]], [123, 456])
        self.assertEqual([c["status"] for c in idx["clips"]], ["local_source", "event_reference"])
        self.assertEqual(idx["clips"][1]["event_id"], 999)
        bank = chunk(b"BKHD", struct.pack("<II", 145, 100)) + chunk(
            b"HIRC", struct.pack("<I", 1) + record(11, 88, body))
        self.assertEqual(hirc_index(bank)["music_tracks"][0]["track_id"], 88)
        with self.assertRaises(ValueError):
            music_track_index(body[:-1], 145)
        with self.assertRaises(ValueError):
            music_track_index(body, 999)

    def test_music_track_rejects_noncodec(self):
        body = struct.pack("<BI", 0, 1) + struct.pack("<IBIIB", 0x20002, 2, 123, 100, 0) + struct.pack("<II", 0, 0)
        with self.assertRaises(ValueError):
            music_track_index(body, 145)

    def test_music_segment_suffix_v128_v145(self):
        for version in (128, 135, 145):
            with self.subTest(version=version):
                body = b"\x00" * 27 + struct.pack("<II", 1, 88)
                body += struct.pack("<ddfBBB", 1000., 0., 140., 4, 4, 255)
                body += struct.pack("<IdI", 0, 1000., 2)
                for marker, pos in [(0x0298DF12, 100.), (0x5BBBD648, 900.)]:
                    body += struct.pack("<Id", marker, pos)
                    body += b"\x00" * (4 if version <= 136 else 1)
                idx = music_segment_candidate(body, version, {88})
                self.assertEqual(idx["status"], "unique_suffix_candidate")
                self.assertEqual(idx["children"], [88])
                self.assertEqual(idx["meter_override_raw"], 255)
                self.assertEqual(idx["entry_ms"], 100.)
                self.assertEqual(idx["exit_ms"], 900.)
                self.assertEqual(music_segment_candidate(body, version, set())["status"], "unresolved")
                self.assertEqual(music_segment_candidate(body[:-1], version, {88})["status"], "unresolved")

    def test_segment_rejects_unknown_version(self):
        with self.assertRaises(ValueError):
            music_segment_candidate(b"", 999, set())

    def test_playlist_tree(self):
        def node(seg, item, children, mode):
            return struct.pack("<IIIIhhhIHBB", seg, item, children, mode, 1, 0, 0, 50000, 0, 0, 0)
        body = b"prefix" + struct.pack("<I", 3) + node(0, 1, 2, 0) + node(10, 2, 0, 0xffffffff) + node(20, 3, 0, 0xffffffff)
        idx = playlist_candidate(body, {10, 20})
        self.assertEqual(idx["status"], "unique_suffix_candidate")
        self.assertEqual([n["parent_index"] for n in idx["nodes"]], [-1, 0, 0])
        self.assertEqual(playlist_candidate(body, {10})["status"], "unresolved")
        self.assertEqual(playlist_candidate(body[:-1], {10, 20})["status"], "unresolved")
        empty = b"prefix" + struct.pack("<I", 1) + node(0, 1, 0, 0)
        self.assertEqual(playlist_candidate(empty, set())["status"], "empty_root_candidate")

    def test_switch_tree(self):
        body = b"prefix" + struct.pack("<BII B I B", 1, 1, 100, 1, 36, 0)
        body += struct.pack("<IIHH", 0, (2 << 16) | 1, 50, 100)
        body += struct.pack("<IIHH", 200, 300, 50, 100)
        body += struct.pack("<IIHH", 201, 0, 50, 100)
        idx = switch_candidate(body, {300})
        self.assertEqual(idx["status"], "unique_suffix_candidate")
        self.assertEqual([n["status"] for n in idx["nodes"]],
                         ["internal", "local_music_object", "external_or_unresolved"])
        self.assertEqual(switch_candidate(body[:-1], {300})["status"], "unresolved")
        empty = b"prefix" + struct.pack("<BIIBIIHH", 1, 0, 12, 0, 0, 1, 50, 100)
        self.assertEqual(switch_candidate(empty, set())["status"], "zero_depth_root_candidate")

    def test_transition_suffix(self):
        prefix = b"\x00" * 30
        for version in (128, 145):
            rule = struct.pack("<IIIII", 1, 1, 0xffffffff, 1, 0xffffffff)
            # rule count, source count/id, destination count/id
            rule += struct.pack("<iIiIIB", 100, 4, -10, 7, 0, 255)
            rule += struct.pack("<iIiII", 200, 4, 0, 0, 0)
            if version != 128:
                rule += struct.pack("<H", 1)
            rule += struct.pack("<HBBB", 0, 1, 0, 0)
            body = prefix + rule
            idx = transition_candidate(body, version, len(body), set())
            self.assertEqual(idx["status"], "unique_rule_suffix_candidate")
            self.assertEqual(idx["rules"][0]["source"]["fade_ms"], 100)
            self.assertEqual(idx["rules"][0]["destination"]["fade_ms"], 200)
            self.assertEqual(transition_candidate(body[:-1], version, len(body)-1, set())["status"], "unresolved")

    def test_music_graph_keeps_media_domain(self):
        data = chunk(b"BKHD", struct.pack("<II", 145, 100)) + chunk(
            b"HIRC", struct.pack("<I", 3)
            + record(4, 99, struct.pack("<BI", 1, 42))
            + record(3, 42, struct.pack("<HIB", 0x0403, 55, 0))
            + record(2, 55, struct.pack("<IBIIB", 0x40001, 2, 99, 20, 0)))
        graph = hirc_index(data)["music_graph"]
        self.assertEqual([e["relation"] for e in graph["edges"]], ["event_action", "play_target", "sound_media"])
        self.assertEqual(graph["edges"][-1]["target_domain"], "media")
        self.assertEqual(graph["edges"][-1]["status"], "payload_unverified")
