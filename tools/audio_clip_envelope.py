"""Sample-domain amplitude envelopes and finite periodic clip expansion."""
import math
from bisect import bisect_right
if __package__:
    from .audio_gain_evaluator import easing
    from .audio_render_plan import ms_to_frame
else:
    from audio_gain_evaluator import easing
    from audio_render_plan import ms_to_frame


def compile_envelope(points):
    if not points or len(points)>65536:
        raise ValueError("invalid envelope point count")
    xs=[]; ys=[]; codes=[]
    for p in points:
        x,y,code=p["frame"],p["amplitude"],p["interpolation_raw"]
        if type(x) is not int or x<0 or not math.isfinite(y) or not 0<=y<=2 or code not in range(10):
            raise ValueError("invalid envelope point")
        if xs and x<=xs[-1]:
            raise ValueError("non-strict envelope frame order")
        xs.append(x); ys.append(y); codes.append(code)
    def value(frame):
        if frame<=xs[0]:
            return ys[0]
        if frame>=xs[-1]:
            return ys[-1]
        i=bisect_right(xs,frame)-1
        t=(frame-xs[i])/(xs[i+1]-xs[i])
        if codes[i]==9:
            return ys[i]
        # Reference fade direction: rising shape, mirrored for descending gain.
        w=easing(codes[i],t) if ys[i]<=ys[i+1] else 1-easing(codes[i],1-t)
        return (1-w)*ys[i]+w*ys[i+1]
    return value


def native_envelope(kind,points,rate):
    if kind not in (0,3,4):
        raise ValueError("unsupported clip filter automation")
    result=[]
    for p in points:
        v=p["to_raw"]
        if not math.isfinite(v) or not (-1<=v<=1 if kind==0 else 0<=v<=1):
            raise ValueError("automation value outside reference domain")
        result.append(dict(frame=ms_to_frame(p["from_raw"]*1000,rate),
                           amplitude=v+1 if kind==0 else v,
                           interpolation_raw=p["interpolation_raw"]))
    compile_envelope(result)
    return result


def repeat_parts(clip,rate,source_frames,max_parts=4096):
    """Periodic source extension, finite and frame bounded; no native loop inference."""
    play,begin,end,duration=(clip[k] for k in ("play_at_ms","begin_trim_ms","end_trim_ms","source_duration_ms"))
    if not all(math.isfinite(v) for v in (play,begin,end,duration)) or duration<=0:
        raise ValueError("invalid native timing")
    if abs(ms_to_frame(duration,rate)-source_frames)>1 or source_frames<=0:
        raise ValueError("native duration disagrees with PCM")
    first=ms_to_frame(begin,rate)
    last=source_frames+ms_to_frame(end,rate)
    origin=ms_to_frame(play+begin,rate)
    if last<=first:
        raise ValueError("empty native clip")
    parts=[]
    cursor=first
    while cursor<last:
        if len(parts)>=max_parts:
            raise ValueError("repeat expansion limit")
        offset=cursor%source_frames
        length=min(last-cursor,source_frames-offset)
        parts.append(dict(source_start=offset,at=origin+cursor-first,frames=length))
        cursor+=length
    return origin,parts
