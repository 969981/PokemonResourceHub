import struct
import tempfile
import unittest
import wave
from pathlib import Path
from tools.audio_bgm_package import match_package, inspect_package, declared_sources

class BGMPackageTests(unittest.TestCase):
    def test_selected_stream_only(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            wav=out/"fixture.wav"
            with wave.open(str(wav),"wb") as f:
                f.setparams((1,2,48000,0,"NONE","not compressed"))
                f.writeframes(b"\0\0"*48)
            payload=wav.read_bytes()
            # AKPK: no languages/banks, two 20-byte stream entries.
            header_size=16+44
            offset=header_size+8
            package=out/"fixture.pck"
            package.write_bytes(b"AKPK"+struct.pack("<5I",header_size,1,0,0,44)
                                +struct.pack("<I",2)+struct.pack("<5I",11,1,len(payload),offset,0)
                                +struct.pack("<5I",99,1,4,offset+len(payload),0)+payload+b"junk")
            r=inspect_package(package,{11:{2},12:{0}},out)
            self.assertEqual(r["package_entries"],2)
            self.assertEqual(r["status_counts"],{"container_verified":1,"missing_stream_or_embedded":1})
            self.assertEqual(r["entries"][0]["wem_header"]["sample_rate"],48000)

    def test_ambiguity_and_declared_sources(self):
        index=dict(sound_sources=[dict(media_id=11,stream_type=2)],
                   music_tracks=[dict(sources=[dict(media_id=11,stream_type=1),
                                              dict(media_id=12,stream_type=0)])])
        self.assertEqual(declared_sources(index),{11:{1,2},12:{0}})
        e=dict(media_id="11",section="stream")
        rows=match_package({11:{2}},[e,dict(e,language_id=2),dict(e,section="bank")])
        self.assertEqual(rows[0]["status"],"ambiguous_stream")
