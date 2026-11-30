"""Explicit sample-domain mix plans, independent of unresolved Wwise semantics."""
import math
from fractions import Fraction

MAX_RATE=192000
MAX_CHANNELS=8
MAX_SECONDS=3600
MAX_CLIPS=4096

def integer(value,name,minimum=0,maximum=None):
    if type(value) is not int or value<minimum or (maximum is not None and value>maximum):
        raise ValueError("invalid "+name)
    return value

def ms_to_frame(ms,rate):
    """Deterministic nearest-frame rounding, ties away from zero."""
    integer(rate,"sample rate",1,MAX_RATE)
    value=Fraction(str(ms))*rate/1000
    sign=-1 if value<0 else 1
    value=abs(value)
    return sign*((2*value.numerator+value.denominator)//(2*value.denominator))

def plan(rate,channels,frames,sources,clips,loop=None):
    integer(rate,"sample rate",1,MAX_RATE)
    integer(channels,"channels",1,MAX_CHANNELS)
    integer(frames,"output frames",1,rate*MAX_SECONDS)
    if len(clips)>MAX_CLIPS:
        raise ValueError("too many clips")
    if loop is not None:
        start,end=loop
        integer(start,"loop start",0,frames-1)
        integer(end,"loop end",start+1,frames)
        loop=[start,end]
    normalized=[]
    for clip in clips:
        sid=clip["source"]
        if sid not in sources:
            raise ValueError("unknown source")
        src=sources[sid]
        if (src["rate"],src["channels"])!=(rate,channels):
            raise ValueError("source format mismatch")
        total=integer(src["frames"],"source frames",1)
        offset=integer(clip["source_start"],"source start",0,total-1)
        count=integer(clip["frames"],"clip frames",1,total-offset)
        at=integer(clip["at"],"clip output start",-rate*MAX_SECONDS,frames-1)
        db=clip.get("gain_db",0.)
        if not isinstance(db,(float,int)) or not math.isfinite(db) or not -120<=db<=24:
            raise ValueError("gain outside supported range")
        # Crop at the explicit output boundary; never repeat source implicitly.
        lo=max(0,at)
        hi=min(frames,at+count)
        if hi<=lo:
            raise ValueError("clip outside output")
        row=dict(source=sid,source_start=offset+lo-at,at=lo,
                 frames=hi-lo,gain_db=db,gain=10**(db/20))
        if "envelopes" in clip:
            envelopes=clip["envelopes"]
            if len(envelopes)>5:
                raise ValueError("too many clip envelopes")
            origin=integer(clip.get("envelope_origin",at),"envelope origin",-rate*MAX_SECONDS,at)
            row.update(envelopes=envelopes,envelope_origin=origin)
        normalized.append(row)
    return dict(rate=rate,channels=channels,frames=frames,clips=normalized,
                loop_frames=loop,loop_end_exclusive=True,
                evidence="explicit_sample_plan",native_playback_verified=False)
