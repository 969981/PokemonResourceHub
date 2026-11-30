"""Opt-in local conversion reuse; no network or artifact publishing."""
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

if __package__:
    from .import_audio_local import sha256, verify_loop_tags
    from .audio_pcm_validation import pcm_summary
else:
    from import_audio_local import sha256, verify_loop_tags
    from audio_pcm_validation import pcm_summary

FIELDS = ("sample_rate", "channels", "samples", "loop_start", "loop_end",
          "loop_evidence", "pcm_validation", "output", "output_sha256", "output_format")

def fingerprint(decoder, ffmpeg, ffprobe):
    """Tie reuse to converter code and resolved executable bytes/version evidence."""
    modules = ("audio_conversion_cache.py", "convert_bgm_allowlist.py",
               "import_audio_local.py", "audio_pcm_validation.py", "audio_name_evidence.py")
    root = Path(__file__).resolve().parent
    record = {"schema": 1, "modules": {n: sha256(root/n) for n in modules}, "tools": {}}
    for name, executable in (("decoder",decoder),("ffmpeg",ffmpeg),("ffprobe",ffprobe)):
        found = shutil.which(executable)
        if not found:
            raise ValueError("missing executable: " + name)
        path = Path(found).resolve()
        record["tools"][name] = {"sha256": sha256(path)}
        if name != "decoder":
            p = subprocess.run([str(path), "-version"], capture_output=True, check=True)
            record["tools"][name]["version_sha256"] = hashlib.sha256(p.stdout).hexdigest()
    return hashlib.sha256(json.dumps(record,sort_keys=True).encode()).hexdigest()

def paths(out, digest, fmt):
    if not re.fullmatch(r"[0-9a-f]{64}", digest) or fmt not in ("wav","flac","opus"):
        raise ValueError("invalid cache key")
    target = out/"decoded"/(digest+"."+fmt)
    manifest = out/"conversion_cache"/(digest+"."+fmt+".json")
    return target, manifest

def store(out, row, fmt, signature):
    if row.get("status") != "decoded":
        return
    target, manifest = paths(out,row["media_sha256"],fmt)
    if row["output"] != target.relative_to(out).as_posix() or sha256(target) != row["output_sha256"]:
        raise ValueError("output changed before cache write")
    record = dict(schema_version=1, source_sha256=row["media_sha256"], format=fmt,
                  fingerprint=signature, result={k:row[k] for k in FIELDS if k in row})
    manifest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=manifest.parent,
                                     prefix=".cache-",delete=False) as f:
        tmp=Path(f.name)
        json.dump(record,f,sort_keys=True)
    try:
        tmp.replace(manifest)
    finally:
        tmp.unlink(missing_ok=True)

def reuse(out, row, fmt, signature, ffmpeg, ffprobe):
    """A cache hit requires matching identity, file hash, full PCM and loop tags."""
    try:
        target, manifest = paths(out,row["media_sha256"],fmt)
        if target.is_symlink() or manifest.is_symlink() or not target.is_file():
            return False
        if out.resolve() not in target.resolve().parents or out.resolve() not in manifest.resolve().parents:
            return False
        record=json.loads(manifest.read_text(encoding="utf-8"))
        if (record["schema_version"],record["source_sha256"],record["format"],record["fingerprint"]) != (
                1,row["media_sha256"],fmt,signature):
            return False
        result=record["result"]
        if (result["output"] != target.relative_to(out).as_posix()
                or result["output_format"] != fmt or sha256(target) != result["output_sha256"]):
            return False
        check=result["pcm_validation"]
        observed=pcm_summary(target,ffmpeg,ffprobe)
        if observed != check["output_pcm"]:
            return False
        source=check["decoder_pcm"]
        if fmt in ("wav","flac"):
            if check["status"] != "pcm_exact" or any(source[k]!=observed[k] for k in
                    ("channels","sample_rate","samples","pcm_s16le_sha256")):
                return False
        else:
            if (check["status"] != "lossy_duration_channels_verified" or observed["sample_rate"]!=48000
                    or source["channels"]!=observed["channels"]
                    or abs(source["samples"]/source["sample_rate"]-observed["samples"]/observed["sample_rate"])>0.002):
                return False
        loop=result["loop_evidence"]
        if loop["status"]=="bounds_valid":
            if not 0<=loop["start"]<loop["end"]<=source["samples"] or loop["sample_rate"]!=source["sample_rate"]:
                return False
            if fmt=="flac":
                if verify_loop_tags(target,loop,ffprobe)!=loop["tags"]:
                    return False
        elif loop["status"]!="not_reported":
            return False
        row.update({k:result[k] for k in FIELDS if k in result})
        row.update(status="decoded",conversion_cache="verified_hit")
        return True
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
        return False
