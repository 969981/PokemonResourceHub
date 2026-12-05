"""Sword/Shield reference codecs and independently rebuilt Max Lair source."""
import sys
import hashlib
from pathlib import Path
from lgpe_native import HERE,digest

sys.path.insert(0,str(HERE/"upstream/SWSH/scripts"))
import swsh_pkl_tool as codec
from export_swsh_special_encounters import decode_raid_record

def decode_swsh(kind,raw):
    effective="wild" if kind in ("wild_hidden","wild_symbol") else kind
    doc=codec.decode(raw,effective)
    if codec.encode(doc)!=raw:
        raise ValueError("SWSH reference byte replay mismatch")
    if effective=="wild":
        return [(a["area_index"],r["slot_index"],r["species"],r["form"],r["level_min"],r["level_max"],r) for a in doc["areas"] for r in codec.export_rows({"kind":"wild","areas":[a]})]
    stride=codec.STRIDE[effective]
    rows=[]
    for i in range(0,len(raw),stride):
        r=decode_raid_record(effective,raw[i:i+stride])
        r["record_index"]=i//stride
        # Nest levels are rank-derived bounds rather than encoded level fields.
        r["level_evidence"]="rank_derived_bounds" if effective=="nest" else "encoded_level"
        lo=r["min_level"] if effective=="nest" else r["level"]
        hi=r["max_level"] if effective=="nest" else r["level"]
        rows.append((None,None,r["species"],r["form"],lo,hi,r))
    return rows

def add_max_lair(db,root,manifest,source,insert,j,safe_read,generated):
    from rebuild_swsh_max_lair import rebuild,SOURCE,REFERENCE
    def verify(rel):
        meta,=[r for r in manifest["payload_index"] if r["game"]=="SWSH" and r["path"]==rel.as_posix()]
        raw=safe_read(root,meta["path"])
        if len(raw)!=meta["bytes"] or digest(raw)!=meta["git_blob"]:
            raise ValueError("SWSH pinned source mismatch")
        return meta,raw
    native,original=verify(SOURCE)
    ref,reference=verify(REFERENCE)
    raw,receipt=rebuild(root)
    if raw!=reference:
        raise ValueError("rebuilt Max Lair mismatch")
    # Detect changes between the pinned read and native rebuild.
    if safe_read(root,native["path"])!=original or safe_read(root,ref["path"])!=reference:
        raise ValueError("source changed during rebuild")
    proof={"source":native,"reference":ref,"rebuild":receipt}
    proof["receipt_sha256"]=hashlib.sha256(j(proof).encode()).hexdigest()
    generated(db,"SWSH","max_lair",REFERENCE.name,raw,proof,"actual_local_native_rebuild_byte_exact",source,insert,j)
