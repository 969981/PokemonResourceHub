"""Native state values and audio bus prefixes; no effective gain inference."""
import math
import struct
if __package__:
    from .audio_track_parameters import Reader, PROPERTIES, read_state_chunk, read_rtpc_chunk
else:
    from audio_track_parameters import Reader, PROPERTIES, read_state_chunk, read_rtpc_chunk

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
        result["full_status"]="unresolved"
        positioning=r.take("B")
        result["positioning_flags_raw"]=positioning
        if positioning&1 and positioning&(16 if version==128 else 2):
            raise ValueError("3D bus positioning branch not implemented")
        aux=r.take("B")
        result["aux_flags_raw"]=aux
        result["user_aux_ids"]=[r.take("I") for _ in range(4)] if aux&8 else []
        if version>=135:
            result["reflections_aux_bus"]=r.take("I")
        flags,maximum,channel,hdr=r.take("BHIB")
        result["bus_settings"]=dict(flags_raw=flags,max_instances=maximum,
             channel_config_raw=channel,channel_count=channel&255,
             channel_config_type=(channel>>8)&15,channel_mask=channel>>12,hdr_flags_raw=hdr)
        recovery,max_duck,count=r.take("ifI")
        if not math.isfinite(max_duck):
            raise ValueError("nonfinite max duck volume")
        r.require(count,18)
        ducks=[]
        for _ in range(count):
            bid,volume,fade_out,fade_in,curve,target=r.take("IfiiBB")
            if not math.isfinite(volume) or curve>9:
                raise ValueError("invalid duck record")
            ducks.append(dict(bus_id=bid,volume_raw=volume,fade_out_ms=fade_out,
                              fade_in_ms=fade_in,curve_raw=curve,target_property_id=target))
        result.update(recovery_time_ms=recovery,max_duck_volume_raw=max_duck,ducking=ducks)
        count=r.take("B")
        result["fx_bypass_raw"]=r.take("B") if count else None
        r.require(count,7)
        result["effects"]=[dict(slot=slot,fx_id=fx,share_set_raw=share,rendered_raw=rendered)
                           for slot,fx,share,rendered in (r.take("BIBB") for _ in range(count))]
        fx,share,attachment=r.take("IBB")
        result.update(mixer_fx_id=fx,mixer_share_set_raw=share,attachment_override_raw=attachment)
        if version>=137:
            count=r.take("B")
            r.require(count,6)
            result["metadata"]=[dict(slot=slot,fx_id=fx,share_set_raw=share)
                                for slot,fx,share in (r.take("BIB") for _ in range(count))]
        read_rtpc_chunk(r,result)
        read_state_chunk(r,result)
        if r.pos!=len(body):
            raise ValueError("unparsed bus tail")
        result.update(full_status="standard_subset_exact_end",node_end_offset=r.pos)
    except (ValueError,struct.error) as exc:
        result.update(error=str(exc),stopped_offset=r.pos)
    return result
