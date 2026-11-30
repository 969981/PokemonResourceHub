"""Reference curve math, not a bit-exact Wwise runtime or inherited gain evaluator.

See docs/AUDIO_RESOURCE_CORE_V1.md for evidence, assumptions and limitations.
The caller supplies the input value, base property, and ordered contributions.
"""
import math
from bisect import bisect_right


def finite(value):
    if not math.isfinite(value):
        raise ValueError("nonfinite curve or gain value")
    return value


def easing(code,t):
    finite(t)
    if not 0 <= t <= 1:
        raise ValueError("ratio outside unit interval")
    if code==0:
        return 1-(1-t)**3
    if code==1:
        return math.sin(math.pi*t/2)
    if code==2:
        return t*(3-t)/2
    if code==3:
        return math.sin(math.pi*t)/2 if t<=0.5 else 1-math.sin(math.pi*(1-t))/2
    if code==4:
        return t
    if code==5:
        return (1-math.cos(math.pi*t))/2
    if code==6:
        return t*(1+t)/2
    if code==7:
        return 1-math.cos(math.pi*t/2)
    if code==8:
        return t**3
    if code==9:
        return float(t==1)
    raise ValueError("unsupported interpolation")


def raw_curve(points,x):
    """Evaluate strictly ordered points; outgoing interpolation, endpoint clamp."""
    finite(x)
    if not points:
        raise ValueError("empty graph")
    xs=[finite(p["from_raw"]) for p in points]
    ys=[finite(p["to_raw"]) for p in points]
    for p in points:
        if p["interpolation_raw"] not in range(10):
            raise ValueError("unsupported interpolation")
    if any(a>=b for a,b in zip(xs,xs[1:])):
        raise ValueError("non-strict graph coordinates")
    if x<=xs[0]:
        return ys[0]
    if x>=xs[-1]:
        return ys[-1]
    i=bisect_right(xs,x)-1
    if x==xs[i]:
        return ys[i]
    ratio=(x-xs[i])/(xs[i+1]-xs[i])
    weight=easing(points[i]["interpolation_raw"],ratio)
    return finite((1-weight)*ys[i]+weight*ys[i+1])


def scale(value,code):
    """Modern reference scaling convention, not hardware FastPow10 precision."""
    finite(value)
    if code==0:
        return value
    if code==2:
        v=max(-1.,min(1.,value))
        return -96.3 if v==-1. else finite(20*math.log10(1+v))
    if code in (3,4):
        return db_to_amplitude(value)
    raise ValueError("unsupported scaling")


def db_to_amplitude(db):
    finite(db)
    try:
        return finite(10.**(db/20.))
    except OverflowError as exc:
        raise ValueError("amplitude overflow") from exc


def accumulate(current,value,code):
    finite(current)
    finite(value)
    if code==1:
        return value
    if code==2:
        return finite(current+value)
    if code==3:
        return finite(current*value)
    if code==5:
        return max(current,value)
    raise ValueError("unsupported accumulation")


def evaluate_property(base,parameter_id,curves,inputs):
    """Evaluate explicitly ordered game-parameter contributions only.

    No assumption that property IDs equal RTPC IDs. Caller identifies the RTPC
    parameter domain and provides its base value and all game-parameter inputs.
    """
    current=finite(base)
    steps=[]
    for curve in curves:
        if curve["parameter_id"]!=parameter_id:
            continue
        if curve["rtpc_type_raw"]!=0:
            raise ValueError("non-game-parameter RTPC requires runtime context")
        key=curve["rtpc_id"]
        if key not in inputs:
            raise ValueError("missing RTPC input")
        raw=raw_curve(curve["points"],inputs[key])
        value=scale(raw,curve["scaling_raw"])
        current=accumulate(current,value,curve["accumulation_raw"])
        steps.append(dict(rtpc_id=key,curve_id=curve["curve_id"],raw_value=raw,
                          scaled_value=value,result=current))
    return dict(value=current,steps=steps,evidence="explicit_reference_math",
                runtime_equivalent=False,inherited_gain_calculated=False)


def evaluate_audit(report,object_key,parameter_id,base,inputs):
    """Select one exact-end track or bus in a local composition audit."""
    composition=report["music_composition"]
    matches=[(r,r.get("parameter_node",{})) for r in composition["tracks"]
             if r["object_key"]==object_key]
    matches.extend((r,r) for r in composition["bus_parameters"] if r["object_key"]==object_key)
    if len(matches)!=1:
        raise ValueError("missing or ambiguous composition object")
    record,node=matches[0]
    if not (node.get("status")=="standard_subset_exact_end" or
            node.get("full_status")=="standard_subset_exact_end"):
        raise ValueError("parameter node not fully parsed for supported subset")
    result=evaluate_property(base,parameter_id,node["rtpc_curves"],inputs)
    return dict(result,object_key=object_key,parameter_id=parameter_id,base_value=base,
                state_context_applied=False,original_playback_verified=False)


def main():
    import argparse
    import json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit",type=Path)
    p.add_argument("--object-key",type=int,required=True)
    p.add_argument("--parameter-id",type=int,required=True)
    p.add_argument("--base",type=float,required=True)
    p.add_argument("--input",action="append",default=[],metavar="RTPC_ID=VALUE")
    args=p.parse_args()
    try:
        inputs={}
        for item in args.input:
            key,value=item.split("=",1)
            rid=int(key)
            if not 0<=rid<=0xffffffff or rid in inputs:
                raise ValueError("invalid or duplicate RTPC input ID")
            inputs[rid]=finite(float(value))
        report=json.loads(args.audit.read_text(encoding="utf-8"))
        result=evaluate_audit(report,args.object_key,args.parameter_id,args.base,inputs)
    except (ValueError,KeyError,OSError) as exc:
        p.error(str(exc))
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
