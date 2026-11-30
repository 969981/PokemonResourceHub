"""Native state values and audio bus prefixes; no effective gain inference."""
import math
import struct
if __package__:
    from .audio_track_parameters import Reader, PROPERTIES
else:
    from audio_track_parameters import Reader, PROPERTIES

ACCUMULATION={0:"None",1:"Exclusive",2:"Additive",3:"Multiply",4:"Boolean",5:"Maximum",6:"Filter"}
SCALING={0:"None",2:"dB",3:"Log",4:"dBToLin"}

def state_index(body,version):
    if version not in (128,135,145):
        raise ValueError("unsupported state version")
    r=Reader(body,0)
    count=r.take("H")
    r.require(count,6)
    ids=[r.take("H") for _ in range(count)]
    if len(set(ids))!=count:
        raise ValueError("duplicate state parameter")
    values=[]
    for pid in ids:
        value=r.take("f")
        if not math.isfinite(value):
            raise ValueError("nonfinite state value")
        values.append(dict(parameter_id=pid,value_raw=value))
    if r.pos!=len(body):
        raise ValueError("state trailing bytes")
    return dict(status="exact_end",properties=values)

def bus_index(body,version):
    r=Reader(body,0)
    result=dict(status="unresolved")
    try:
        if version not in (128,135,145):
            raise ValueError("unsupported bus version")
        parent=r.take("I")
        result["override_bus_id"]=parent
        if not parent:
            result["device_share_set_id"]=r.take("I")
        count=r.take("B")
        r.require(count,5)
        ids=[r.take("B") for _ in range(count)]
        if len(set(ids))!=count:
            raise ValueError("duplicate bus property")
        props=[]
        for pid in ids:
            bits=r.take("I")
            value=struct.unpack("<f",struct.pack("<I",bits))[0]
            row=dict(property_id=pid,property_name=PROPERTIES.get(pid),value_bits=bits)
            if pid in PROPERTIES and math.isfinite(value):
                row["float_value_candidate"]=value
            props.append(row)
        result.update(properties=props,property_prefix_end=r.pos,status="property_prefix_parsed")
        # Further positioning/aux/ducking/FX/state/RTPC fields require independent parsing.
    except (ValueError,struct.error) as exc:
        result.update(error=str(exc),stopped_offset=r.pos)
    return result
