"""Conservative sequential MusicTrack node parser for standard Wwise 128/135/145.

Only the supported structural subset is decoded. Unsupported positioning/state/RTPC
branches stop parsing; the mode is never guessed from a suffix.
"""
import struct
import math

TRACK_TYPES={0:"Normal",1:"Random",2:"Sequence",3:"Switch"}
PROPERTIES={0:"Volume",1:"LFE",2:"Pitch",3:"LPF",4:"HPF",5:"BusVolume",6:"MakeUpGain",7:"Priority"}


class Reader:
    def __init__(self, body, pos):
        self.body,self.pos=body,pos
    def take(self, fmt):
        size=struct.calcsize("<"+fmt)
        if self.pos+size>len(self.body):
            raise ValueError("truncated parameter node")
        r=struct.unpack_from("<"+fmt,self.body,self.pos)
        self.pos+=size
        return r[0] if len(r)==1 else r
    def require(self, count, width):
        if count>(len(self.body)-self.pos)//width:
            raise ValueError("count exceeds node bounds")


def parse_track_node(body, pos, version):
    r=Reader(body,pos)
    result=dict(status="unresolved",node_offset=pos,layout="standard_modern_subset")
    try:
        if version not in (128,135,145):
            raise ValueError("unsupported node version")
        override,count=r.take("BB")
        result["fx_override_raw"]=override
        result["fx_bypass_raw"]=r.take("B") if count else None
        r.require(count,7)
        result["effects"]=[dict(slot=slot,fx_id=fx,share_set_raw=share,rendered_raw=rendered)
                           for slot,fx,share,rendered in (r.take("BIBB") for _ in range(count))]
        if version>=137:
            override,count=r.take("BB")
            result["metadata_override_raw"]=override
            r.require(count,6)
            result["metadata"]=[dict(slot=slot,fx_id=fx,share_set_raw=share)
                                for slot,fx,share in (r.take("BIB") for _ in range(count))]
        attachment,bus,parent,priority=r.take("BIIB")
        result.update(attachment_override_raw=attachment,override_bus_id=bus,
                      direct_parent_id=parent,priority_flags_raw=priority)
        for name,width in (("properties",4),("property_ranges",8)):
            count=r.take("B")
            r.require(count,width+1)
            ids=[r.take("B") for _ in range(count)]
            if len(set(ids))!=count:
                raise ValueError("duplicate property ID")
            result[name]=[]
            for pid in ids:
                vals=[r.take("I") for _ in range(width//4)]
                entry=dict(property_id=pid,property_name=PROPERTIES.get(pid),value_bits=vals)
                if pid in PROPERTIES:
                    floats=[struct.unpack("<f",struct.pack("<I",v))[0] for v in vals]
                    if all(math.isfinite(v) for v in floats):
                        entry["float_values_candidate"]=floats
                result[name].append(entry)
        result["property_prefix_end"]=r.pos
        positioning=r.take("B")
        result["positioning_flags_raw"]=positioning
        if positioning & 1 and positioning & (16 if version==128 else 2):
            raise ValueError("3D positioning branch not implemented")
        aux=r.take("B")
        result["aux_flags_raw"]=aux
        result["user_aux_ids"]=[r.take("I") for _ in range(4)] if aux&8 else []
        # Standard v135/145 layout; custom v135 variants not supported.
        if version>=135:
            result["reflections_aux_bus"]=r.take("I")
        flags,queue,maximum,below,hdr=r.take("BBHBB")
        result["advanced_settings"]=dict(flags_raw=flags,queue_raw=queue,
                                         max_instances=maximum,below_raw=below,hdr_raw=hdr)
        if r.take("B")!=0:
            raise ValueError("nonempty state property list not implemented")
        if r.take("B")!=0:
            raise ValueError("nonempty state group list not implemented")
        if r.take("H")!=0:
            raise ValueError("nonempty RTPC list not implemented")
        mode=r.take("B")
        if mode not in TRACK_TYPES:
            raise ValueError("unknown track type")
        switch=None
        if mode==3:
            kind,group,default,count=r.take("BIII")
            if kind not in (0,1):
                raise ValueError("unknown switch group type")
            r.require(count,4)
            values=[r.take("I") for _ in range(count)]
            fi,curve,offset,sync,cue,di,dcurve,doffset=r.take("iIiIIiIi")
            if curve>9 or dcurve>9 or sync>9:
                raise ValueError("unsupported switch transition enum")
            switch=dict(group_type_raw=kind,group_id=group,default_switch_id=default,
                        associations=values,source_fade_ms=fi,source_curve_raw=curve,
                        source_offset_ms=offset,sync_type_raw=sync,cue_filter_hash=cue,
                        destination_fade_ms=di,destination_curve_raw=dcurve,destination_offset_ms=doffset)
        lookahead=r.take("i")
        if r.pos!=len(body):
            raise ValueError("unparsed track tail")
        result.update(status="standard_subset_exact_end",track_type_raw=mode,
                      track_type=TRACK_TYPES[mode],lookahead_ms=lookahead,
                      switch=switch,node_end_offset=r.pos)
    except (ValueError,struct.error) as exc:
        result.update(error=str(exc),stopped_offset=r.pos)
    return result
