"""Verify complete decoded PCM output, separately from container metadata."""
import hashlib
import json
import subprocess
import tempfile

def pcm_summary(path, ffmpeg="ffmpeg", ffprobe="ffprobe"):
    raw = subprocess.run([ffprobe, "-v", "error", "-select_streams", "a:0",
                          "-show_entries", "stream=codec_name,channels,sample_rate",
                          "-of", "json", str(path)], capture_output=True, check=True)
    streams = json.loads(raw.stdout)["streams"]
    if len(streams) != 1:
        raise ValueError("expected an audio stream")
    stream = streams[0]
    channels, rate = int(stream["channels"]), int(stream["sample_rate"])
    if channels <= 0 or rate <= 0:
        raise ValueError("invalid PCM parameters")
    digest, total = hashlib.sha256(), 0
    with tempfile.TemporaryFile() as err, subprocess.Popen(
            [ffmpeg, "-nostdin", "-v", "error", "-xerror", "-i", str(path),
             "-map", "0:a:0", "-f", "s16le", "-acodec", "pcm_s16le", "-"],
            stdout=subprocess.PIPE, stderr=err) as proc:
        try:
            for block in iter(lambda: proc.stdout.read(1024 * 1024), b""):
                digest.update(block)
                total += len(block)
            if proc.wait():
                err.seek(0)
                raise ValueError("PCM decode failed: " + err.read(1500).decode(errors="replace"))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
    if not total or total % (2 * channels):
        raise ValueError("empty or misaligned PCM")
    return dict(codec=stream["codec_name"], channels=channels, sample_rate=rate,
                samples=total // (2 * channels), pcm_s16le_sha256=digest.hexdigest())

def verify_transcode(source, target, fmt, ffmpeg="ffmpeg", ffprobe="ffprobe"):
    a = pcm_summary(source, ffmpeg, ffprobe)
    b = pcm_summary(target, ffmpeg, ffprobe)
    if a["codec"] != "pcm_s16le":
        raise ValueError("expected 16-bit decoder WAV")
    expected = {"wav": "pcm_s16le", "flac": "flac", "opus": "opus"}[fmt]
    if b["codec"] != expected or a["channels"] != b["channels"]:
        raise ValueError("output codec or channel mismatch")
    if fmt in ("wav", "flac"):
        if (a["sample_rate"], a["samples"], a["pcm_s16le_sha256"]) != (
                b["sample_rate"], b["samples"], b["pcm_s16le_sha256"]):
            raise ValueError("lossless PCM mismatch")
        status = "pcm_exact"
    else:
        if b["sample_rate"] != 48000:
            raise ValueError("unexpected Opus decoded sample rate")
        if abs(a["samples"] / a["sample_rate"] - b["samples"] / b["sample_rate"]) > 0.002:
            raise ValueError("Opus duration mismatch")
        status = "lossy_duration_channels_verified"
    return dict(status=status, decoder_pcm=a, output_pcm=b,
                duration_delta_ms=(b["samples"]/b["sample_rate"]-a["samples"]/a["sample_rate"])*1000)
