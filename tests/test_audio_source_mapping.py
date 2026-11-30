import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from tools.audio_source_mapping import build_map
from tools.audio_segment_batch import prepare
from tools.audio_pcm_validation import verify_transcode
from tools.audio_pcm_render import digest
from test_audio_segment_renderer import fixture

def audit_fixture(root,fmt="flac"):
    report,mapping=fixture(root)
    sha,src=next(iter(mapping.items()))
    wav=Path(src["path"])
    decoded=root/"decoded_root"
    (decoded/"decoded").mkdir(parents=True)
    target=decoded/"decoded"/(sha+"."+fmt)
    if fmt=="wav":
        shutil.copyfile(wav,target)
    else:
        subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(wav),"-c:a","flac",str(target)],check=True)
    row=dict(media_sha256=sha,status="decoded",output_format=fmt,
             output=f"decoded/{sha}.{fmt}",output_sha256=digest(target),
             selected_payload=dict(media_sha256=sha,completeness="full_riff_candidate"),
             pcm_validation=verify_transcode(wav,target,fmt))
    report["entries"]=[row]
    return report,decoded,root/"pcm",sha,target

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"requires ffmpeg and ffprobe")
class SourceMappingTests(unittest.TestCase):
    def test_lossless_flac_to_wav(self):
        with tempfile.TemporaryDirectory() as td:
            r,root,out,sha,target=audit_fixture(Path(td))
            m=build_map(r,root,out,required_hashes=[sha])
            s=m["sources"][sha]
            self.assertEqual(s["frames"],10)
            self.assertEqual(s["pcm_s16le_sha256"],r["entries"][0]["pcm_validation"]["decoder_pcm"]["pcm_s16le_sha256"])
            self.assertEqual(digest(Path(s["path"])),s["wav_sha256"])
            self.assertEqual(build_map(r,root,out),m)

    def test_reject_identity_and_lossy(self):
        with tempfile.TemporaryDirectory() as td:
            r,root,out,sha,target=audit_fixture(Path(td),"wav")
            row=r["entries"][0]
            row["output_format"]="opus"
            with self.assertRaises(ValueError):
                build_map(r,root,out)
            row["output_format"]="wav"
            row["selected_payload"]["media_sha256"]="b"*64
            with self.assertRaises(ValueError):
                build_map(r,root,out)
            row["selected_payload"]["media_sha256"]=sha
            target.write_bytes(target.read_bytes()+b"x")
            with self.assertRaises(ValueError):
                build_map(r,root,out)

    def test_reject_existing_pcm_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            r,root,out,sha,target=audit_fixture(Path(td),"wav")
            build_map(r,root,out)
            wav=out/(sha+".wav")
            data=bytearray(wav.read_bytes())
            data[-1]^=1
            wav.write_bytes(data)
            with self.assertRaises(ValueError):
                build_map(r,root,out)

    def test_segment_batch_plan_and_failure(self):
        with tempfile.TemporaryDirectory() as td:
            r,root,out,sha,target=audit_fixture(Path(td),"wav")
            ctx=dict(rate=1000,channels=1,gains_db={"2":0.,"3":0.})
            result=prepare(r,root,out,{1:ctx,999:ctx})
            self.assertEqual(result["planned"],1)
            self.assertEqual(result["segments"][0]["status"],"planned")
            self.assertEqual(result["segments"][1]["status"],"unresolved")
            self.assertEqual(result["segments"][0]["plan"]["source_wav_sha256"][sha],digest(out/(sha+".wav")))
