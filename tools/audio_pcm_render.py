"""Block-wise PCM16 WAV rendering of explicit plans; no original-runtime simulation."""
import array
import hashlib
import json
import os
import sys
import tempfile
import wave
from contextlib import ExitStack
from pathlib import Path
if __package__:
    from .audio_render_plan import plan, integer
    from .audio_clip_envelope import compile_envelope
else:
    from audio_render_plan import plan, integer
    from audio_clip_envelope import compile_envelope


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        while data:=f.read(1024*1024):
            h.update(data)
    return h.hexdigest()


def render(spec,output,block_frames=4096):
    integer(block_frames,"block frames",1,65536)
    output=Path(output).resolve()
    if output.suffix.lower()!=".wav":
        raise ValueError("PCM16 WAV output required")
    paths={sid:Path(p).resolve() for sid,p in spec["sources"].items()}
    if output in paths.values():
        raise ValueError("output aliases an input")
    if output.exists():
        raise ValueError("output already exists")
    output.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with ExitStack() as stack:
            readers={}
            metadata={}
            for sid,path in paths.items():
                w=stack.enter_context(wave.open(str(path),"rb"))
                if w.getsampwidth()!=2 or w.getcomptype()!="NONE":
                    raise ValueError("only uncompressed PCM16 WAV is supported")
                readers[sid]=w
                metadata[sid]=dict(rate=w.getframerate(),channels=w.getnchannels(),
                                   frames=w.getnframes(),sha256=digest(path))
            expected=spec.get("source_wav_sha256")
            if expected is not None:
                if set(expected)!=set(metadata) or any(expected[sid]!=m["sha256"] for sid,m in metadata.items()):
                    raise ValueError("planned source WAV identity mismatch")
            p=plan(spec["rate"],spec["channels"],spec["frames"],metadata,spec["clips"],spec.get("loop_frames"))
            envelopes=[list(map(compile_envelope,c.get("envelopes",[]))) for c in p["clips"]]
            channels=p["channels"]
            if p["frames"]*channels*2>0xffffffff-64:
                raise ValueError("output exceeds standard RIFF size")
            with tempfile.NamedTemporaryFile(dir=output.parent,suffix=".wav",delete=False) as f:
                tmp=Path(f.name)
            clipped=0
            peak=0.
            with wave.open(str(tmp),"wb") as dst:
                dst.setnchannels(channels)
                dst.setsampwidth(2)
                dst.setframerate(p["rate"])
                for start in range(0,p["frames"],block_frames):
                    end=min(p["frames"],start+block_frames)
                    accum=[0.] *((end-start)*channels)
                    for clip,curves in zip(p["clips"],envelopes):
                        lo=max(start,clip["at"])
                        hi=min(end,clip["at"]+clip["frames"])
                        if lo>=hi:
                            continue
                        w=readers[clip["source"]]
                        w.setpos(clip["source_start"]+lo-clip["at"])
                        samples=array.array("h")
                        samples.frombytes(w.readframes(hi-lo))
                        if sys.byteorder!="little":
                            samples.byteswap()
                        if len(samples)!=(hi-lo)*channels:
                            raise ValueError("truncated PCM source")
                        base=(lo-start)*channels
                        gain=clip["gain"]
                        if curves:
                            for j in range(hi-lo):
                                amp=gain
                                for curve in curves:
                                    amp*=curve(lo+j-clip["envelope_origin"])
                                for ch in range(channels):
                                    i=j*channels+ch
                                    accum[base+i]+=samples[i]*amp
                        else:
                            for i,v in enumerate(samples):
                                accum[base+i]+=v*gain
                    pcm=array.array("h")
                    for value in accum:
                        peak=max(peak,abs(value))
                        q=round(value)
                        if q<-32768 or q>32767:
                            clipped+=1
                        pcm.append(max(-32768,min(32767,q)))
                    if sys.byteorder!="little":
                        pcm.byteswap()
                    dst.writeframesraw(pcm.tobytes())
            # Verify source identities again, plus the produced WAV metadata.
            for sid,path in paths.items():
                if digest(path)!=metadata[sid]["sha256"]:
                    raise ValueError("source changed during rendering")
            with wave.open(str(tmp),"rb") as check:
                if (check.getframerate(),check.getnchannels(),check.getnframes(),check.getsampwidth())!=(p["rate"],channels,p["frames"],2):
                    raise ValueError("output WAV verification failed")
            result=dict(plan=p,sources=metadata,output_sha256=digest(tmp),
                        clipped_samples=clipped,preclip_peak=peak,
                        loop_metadata_embedded=False,original_playback_verified=False)
            # Publish without overwriting even if another process created output.
            os.link(tmp,output)
            return result
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    try:
        spec=json.loads(args.plan.read_text(encoding="utf-8"))
        result=render(spec,args.output)
    except (ValueError,KeyError,OSError,wave.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
