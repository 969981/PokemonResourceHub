"""Deterministic reference subtrack selection; not Wwise runtime RNG."""
import hashlib
from itertools import product


def select(track,context=None):
    node=track.get("parameter_node",{})
    if node.get("status")!="standard_subset_exact_end":
        raise ValueError("unresolved track parameters")
    mode=node.get("track_type")
    n=track.get("subtrack_count")
    if type(n) is not int or not 1<=n<=4096:
        raise ValueError("invalid subtrack count")
    if mode=="Normal":
        if n!=1:
            raise ValueError("only single-subtrack Normal supported")
        return dict(mode=mode,selected=[0],policy="normal")
    if context is None:
        raise ValueError("dynamic track requires selection context")
    if mode in ("Random","Sequence"):
        if "subtrack" in context:
            i=context["subtrack"]
            if type(i) is not int or not 0<=i<n:
                raise ValueError("invalid explicit subtrack")
            return dict(mode=mode,selected=[i],policy="explicit_variant")
        visit=context.get("visit")
        if type(visit) is not int or not 0<=visit<=2**63-1:
            raise ValueError("explicit nonnegative visit required")
        if mode=="Sequence":
            i=visit%n
            return dict(mode=mode,selected=[i],policy="zero_based_visit_modulo",visit=visit)
        seed=context.get("seed")
        if type(seed) is not int or not 0<=seed<=2**64-1:
            raise ValueError("explicit uint64 seed required")
        key=track["object_key"]
        # Stable across processes and Python versions; not native RNG.
        i=int.from_bytes(hashlib.sha256(f"{seed}:{key}:{visit}".encode("ascii")).digest(),"big")%n
        return dict(mode=mode,selected=[i],policy="sha256_reference_random",seed=seed,visit=visit)
    if mode=="Switch":
        s=node.get("switch")
        if not s or len(s["associations"])!=n:
            raise ValueError("switch association count mismatch")
        value=context.get("value")
        if context.get("use_default") is True:
            if "value" in context:
                raise ValueError("explicit switch or default, not both")
            value=s["default_switch_id"]
        if type(value) is not int or not 0<=value<=0xffffffff:
            raise ValueError("explicit switch value required")
        selected=[i for i,v in enumerate(s["associations"]) if v==value]
        if not selected and value!=s["default_switch_id"]:
            raise ValueError("unmapped switch value")
        return dict(mode=mode,selected=selected,policy="explicit_switch",
                    group_id=s["group_id"],group_type_raw=s["group_type_raw"],value=value)
    raise ValueError("unsupported track mode")


def variants(tracks,limit=256):
    """Enumerate per-track options; keep same switch group value consistent."""
    if type(limit) is not int or not 1<=limit<=4096:
        raise ValueError("invalid variant limit")
    axes=[]; switches={}
    for t in tracks:
        key=t["object_key"]
        node=t.get("parameter_node",{})
        mode=node.get("track_type")
        if mode=="Normal":
            select(t)
        elif mode in ("Random","Sequence"):
            n=t.get("subtrack_count")
            if type(n) is not int or not 1<=n<=4096:
                raise ValueError("invalid subtrack count")
            axes.append([{key:{"subtrack":i}} for i in range(n)])
        elif mode=="Switch":
            s=node.get("switch")
            if not s or len(s["associations"])!=t.get("subtrack_count"):
                raise ValueError("invalid switch associations")
            group=(s["group_type_raw"],s["group_id"])
            values=set(s["associations"])|{s["default_switch_id"]}
            if group not in switches:
                switches[group]=([],values)
            keys,common=switches[group]
            keys.append(key)
            common.intersection_update(values)
        else:
            raise ValueError("unsupported track mode")
    for keys,values in switches.values():
        if not values:
            raise ValueError("no common explicit switch value")
        axes.append([{key:{"value":v} for key in keys} for v in sorted(values)])
    count=1
    for axis in axes:
        count*=len(axis)
        if count>limit:
            raise ValueError("variant matrix exceeds limit")
    result=[]
    for combo in product(*axes):
        context={}
        for part in combo:
            context.update(part)
        for t in tracks:
            select(t,context.get(t["object_key"]))
        result.append(context)
    return result
