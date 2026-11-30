"""Export explicit mixes with verified WAV sampler loops or lossless FLAC tags."""
import json
import os
import struct
import subprocess
import tempfile
import wave
from pathlib import Path
if __package__:
    from .audio_pcm_render import render, digest
    from .audio_pcm_validation import verify_transcode
    from .import_audio_local import verify_loop_tags
else:
    from audio_pcm_render import render, digest
    from audio_pcm_validation import verify_transcode
    from import_audio_local import verify_loop_tags


def wav_loop(path):
    """Read a single forward sampler loop; normalize inclusive RIFF end to exclusive."""
    with Path(path).open("rb") as f:
        tag,size,kind=struct.unpack("<4sI4s",f.read(12))
        if tag!=b"RIFF" or kind!=b"WAVE" or size+8!=os.fstat(f.fileno()).st_size:
            raise ValueError("invalid RIFF size")
        loop=None
        while f.tell()<size+8:
            tag,n=struct.unpack("<4sI",f.read(8))
            end=f.tell()+n+(n&1)
            if end>size+8:
                raise ValueError("truncated RIFF chunk")
            if tag==b"smpl":
                if loop is not None or n!=60:
                    raise ValueError("unsupported sampler loop layout")
                fields=struct.unpack("<15I",f.read(60))
                if fields[7]!=1 or fields[8]!=0 or fields[10]!=0 or fields[13]!=0 or fields[14]!=0:
                    raise ValueError("unsupported sampler loop semantics")
                loop=[fields[11],fields[12]+1]
            f.seek(end)
    if loop is not None:
        with wave.open(str(path),"rb") as w:
            if not 0<=loop[0]<loop[1]<=w.getnframes():
                raise ValueError("sampler loop outside PCM")
    return loop


def append_wav_loop(path,loop):
    path=Path(path)
    if wav_loop(path) is not None:
        raise ValueError("existing sampler loop")
    with wave.open(str(path),"rb") as w:
        start,end=loop
        if not 0<=start<end<=w.getnframes():
            raise ValueError("loop outside PCM")
        rate=w.getframerate()
    payload=struct.pack("<15I",0,0,round(1e9/rate),60,0,0,0,1,0,
                        0,0,start,end-1,0,0)
    size=path.stat().st_size+8+len(payload)-8
    if size>0xffffffff:
        raise ValueError("RIFF size overflow")
    with path.open("r+b") as f:
        f.seek(0,2)
        f.write(struct.pack("<4sI",b"smpl",len(payload))+payload)
        f.seek(4)
        f.write(struct.pack("<I",size))
    if wav_loop(path)!=list(loop):
        raise ValueError("WAV sampler loop roundtrip mismatch")


def export(spec,output,ffmpeg="ffmpeg",ffprobe="ffprobe",block_frames=4096):
    output=Path(output).resolve()
    fmt=output.suffix.lower()
    if fmt not in (".wav",".flac"):
        raise ValueError("WAV or FLAC output required")
    if output.exists() or output in {Path(p).resolve() for p in spec["sources"].values()}:
        raise ValueError("output exists or aliases source")
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as td:
        wav=Path(td)/"mix.wav"
        result=render(spec,wav,block_frames)
        loop=result["plan"]["loop_frames"]
        candidate=Path(td)/("export"+fmt)
        if fmt==".wav":
            # Copy the source mix to verify exact PCM after metadata editing.
            import shutil
            shutil.copyfile(wav,candidate)
            if loop:
                append_wav_loop(candidate,loop)
            if wav_loop(candidate)!=loop:
                raise ValueError("WAV loop mismatch")
            tags=None
        else:
            args=[ffmpeg,"-nostdin","-v","error","-xerror","-i",str(wav),
                  "-map","0:a:0","-c:a","flac","-sample_fmt","s16"]
            if loop:
                for key,val in (("LOOPSTART",loop[0]),("LOOPEND",loop[1]),("LOOPLENGTH",loop[1]-loop[0])):
                    args+=["-metadata",f"{key}={val}"]
            subprocess.run(args+[str(candidate)],check=True,capture_output=True)
            tags=verify_loop_tags(candidate,dict(start=loop[0],end=loop[1]),ffprobe) if loop else None
        validation=verify_transcode(wav,candidate,fmt[1:],ffmpeg,ffprobe)
        result.update(output_sha256=digest(candidate),format=fmt[1:],pcm_validation=validation,
                      loop_metadata_embedded=loop is not None,loop_tags=tags,
                      loop_storage=("wav_smpl" if fmt==".wav" else "flac_comments") if loop else None)
        os.link(candidate,output)
        return result


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--ffprobe",default="ffprobe")
    a=p.parse_args()
    try:
        result=export(json.loads(a.plan.read_text(encoding="utf-8")),a.output,a.ffmpeg,a.ffprobe)
    except (OSError,ValueError,KeyError,RuntimeError,struct.error,wave.Error,subprocess.CalledProcessError) as exc:
        p.error(str(exc))
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
