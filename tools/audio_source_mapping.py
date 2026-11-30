"""Build local PCM source maps from verified lossless package audit rows."""
import json
import os
import re
import subprocess
import tempfile
import wave
from pathlib import Path
if __package__:
    from .audio_pcm_render import digest
    from .audio_pcm_validation import pcm_summary
else:
    from audio_pcm_render import digest
    from audio_pcm_validation import pcm_summary

HASH=re.compile(r"[0-9a-f]{64}")
PCM_FIELDS=("sample_rate","channels","samples","pcm_s16le_sha256")

def hash_value(value):
    if not isinstance(value,str) or not HASH.fullmatch(value):
        raise ValueError("invalid SHA256")
    return value

def pcm_identity(p):
    return tuple(p[k] for k in PCM_FIELDS)

def verified_row(row,root,ffmpeg,ffprobe):
    sha=hash_value(row["media_sha256"])
    if row["status"]!="decoded" or row["output_format"] not in ("wav","flac"):
        raise ValueError("lossless decoded source required")
    selected=row["selected_payload"]
    if selected["media_sha256"]!=sha or selected["completeness"]!="full_riff_candidate":
        raise ValueError("selected media identity mismatch")
    fmt=row["output_format"]
    expected=f"decoded/{sha}.{fmt}"
    if row["output"]!=expected:
        raise ValueError("noncanonical decoded path")
    path=root/expected
    if path.is_symlink() or root not in path.resolve().parents or not path.is_file():
        raise ValueError("invalid decoded path")
    if digest(path)!=hash_value(row["output_sha256"]):
        raise ValueError("decoded file identity mismatch")
    check=row["pcm_validation"]
    if check["status"]!="pcm_exact" or check["decoder_pcm"]["codec"]!="pcm_s16le":
        raise ValueError("missing exact PCM validation")
    observed=pcm_summary(path,ffmpeg,ffprobe)
    if observed!=check["output_pcm"] or pcm_identity(observed)!=pcm_identity(check["decoder_pcm"]):
        raise ValueError("decoded PCM identity mismatch")
    if observed["codec"]!=("flac" if fmt=="flac" else "pcm_s16le"):
        raise ValueError("unexpected decoded codec")
    return sha,path,observed

def materialize_wav(path,target,expected,ffmpeg,ffprobe):
    def check(wav):
        observed=pcm_summary(wav,ffmpeg,ffprobe)
        if observed["codec"]!="pcm_s16le" or pcm_identity(observed)!=pcm_identity(expected):
            raise ValueError("materialized WAV PCM mismatch")
        with wave.open(str(wav),"rb") as w:
            if (w.getframerate(),w.getnchannels(),w.getnframes(),w.getsampwidth(),w.getcomptype())!=(
                expected["sample_rate"],expected["channels"],expected["samples"],2,"NONE"):
                raise ValueError("unsupported renderer WAV layout")
        return digest(wav)
    if target.exists():
        if target.is_symlink():
            raise ValueError("symlink WAV target")
        return check(target)
    with tempfile.TemporaryDirectory(dir=target.parent) as td:
        tmp=Path(td)/"source.wav"
        subprocess.run([ffmpeg,"-nostdin","-v","error","-xerror","-i",str(path),
                        "-map","0:a:0","-c:a","pcm_s16le",str(tmp)],check=True,capture_output=True)
        sha=check(tmp)
        os.link(tmp,target)
        return sha

def build_map(report,decoded_root,wav_root,*,required_hashes=None,ffmpeg="ffmpeg",ffprobe="ffprobe"):
    root=Path(decoded_root).resolve()
    out=Path(wav_root).resolve()
    if root==out or root in out.parents or out in root.parents:
        raise ValueError("decoded and PCM roots must be separate")
    if not root.is_dir():
        raise ValueError("decoded root missing")
    out.mkdir(parents=True,exist_ok=True)
    wanted=None if required_hashes is None else {hash_value(s) for s in required_hashes}
    groups={}
    for r in report["entries"]:
        sha=r.get("media_sha256")
        if r.get("status")=="decoded" and (wanted is None or sha in wanted):
            groups.setdefault(hash_value(sha),[]).append(r)
    if wanted is not None and set(groups)!=wanted:
        raise ValueError("missing required decoded media")
    result={}
    for sha,rows in sorted(groups.items()):
        first=None
        for row in rows:
            _,path,observed=verified_row(row,root,ffmpeg,ffprobe)
            identity=(path,pcm_identity(observed))
            if first is None:
                first=identity
            elif identity!=first:
                raise ValueError("conflicting media conversion records")
        target=out/(sha+".wav")
        wav_sha=materialize_wav(path,target,observed,ffmpeg,ffprobe)
        if digest(path)!=rows[0]["output_sha256"]:
            raise ValueError("decoded source changed during mapping")
        result[sha]=dict(path=str(target),wav_sha256=wav_sha,
                         decoded_output_sha256=rows[0]["output_sha256"],
                         pcm_s16le_sha256=observed["pcm_s16le_sha256"],
                         rate=observed["sample_rate"],channels=observed["channels"],frames=observed["samples"])
    return dict(sources=result,count=len(result),provenance="verified_audit_output_to_pcm",
                original_wem_redecoded=False,original_playback_verified=False)

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit",type=Path)
    p.add_argument("decoded_root",type=Path)
    p.add_argument("wav_root",type=Path)
    p.add_argument("--media-sha256",action="append")
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--ffprobe",default="ffprobe")
    a=p.parse_args()
    try:
        r=build_map(json.loads(a.audit.read_text(encoding="utf-8")),a.decoded_root,a.wav_root,
                    required_hashes=a.media_sha256,ffmpeg=a.ffmpeg,ffprobe=a.ffprobe)
    except (ValueError,KeyError,OSError,wave.Error,subprocess.SubprocessError) as exc:
        p.error(str(exc))
    print(json.dumps(r,indent=2,allow_nan=False))

if __name__=="__main__":
    main()
