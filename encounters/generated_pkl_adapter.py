"""SV/PLA reference and locally generated PKL ingestion, with separated provenance."""
import hashlib
import importlib.util
import json
from pathlib import Path
import urllib.request
from lgpe_native import HERE,digest

SV_PIN="0660d1e1f4924b8478daec73281bb8071a82ad19"
PLA_PIN="a5311f9f55a84376fd2e2499b25d9fb9640d9f2d"
REFS=[
 ("SV","wild","Gen9","wild_paldea",SV_PIN,"2ce6091563fa5a5d8d2bf1549da76b5f3167d73e",218096,26861),
 ("SV","fixed","Gen9","fixed_paldea",SV_PIN,"9f214001a457710ae4b36990013ba401f97c7587",19540,977),
 ("SV","raid_paldea","Gen9","gem_paldea",SV_PIN,"9a56a82e031decf696b735fb2cf046aff3be2a47",10896,454),
 ("SV","raid_kitakami","Gen9","gem_kitakami",SV_PIN,"6958317e9095dbc28db41fcceeeae8bbd0ed7ee4",3192,133),
 ("SV","raid_blueberry","Gen9","gem_blueberry",SV_PIN,"523514c844aabe536e68306b048e3c6568e0748b",2712,113),
 ("PLA","wild","Gen8","la",PLA_PIN,"1ddcd7340389d96ccc8374b740156b5b03ccfa73",86760,7132),
 ("SWSH","wild_hidden","Gen8","sw_hidden",SV_PIN,"e62bfd1785a6774346e950f262f5df409172147c",4720,863),
 ("SWSH","wild_symbol","Gen8","sw_symbol",SV_PIN,"66d2c4cfcd5a96c66d63f7a2db6952233417a215",6476,1050),
 ("SWSH","wild_hidden","Gen8","sh_hidden",SV_PIN,"f6f9ab82fc18bcc2d1f953f594c5224cf3506547",4696,855),
 ("SWSH","wild_symbol","Gen8","sh_symbol",SV_PIN,"2b0a19055a2c08b195b6febf0dd4ec02ec97323d",6508,1057),
 ("SWSH","nest","Gen8","sw_nest",SV_PIN,"fbd5a0beb755c17af2250886eba282b87d2ee1d9",21560,2156),
 ("SWSH","nest","Gen8","sh_nest",SV_PIN,"5464521288f52e8896b03c81ac285d2491a3f7f6",21510,2151),
 ("SWSH","dist","Gen8","sw_dist",SV_PIN,"0930b24650067c1a04c4e615c01b9fa96319ae72",18736,1171),
 ("SWSH","dist","Gen8","sh_dist",SV_PIN,"d3bead9dd7797cf1578b1a415a8a5ee7a69af255",18864,1179),
 ("SWSH","max_lair","Gen8","swsh_underground",SV_PIN,"4026654b95032f01c058e5300240befe6c5268fe",3822,273),
 ("ZA","wild","Gen9","za",PLA_PIN,"60949ce26a6803037118258ac615ff1a5da2338e",9568,1121),
 ("ZA","hyperspace","Gen9","hyperspace_za",PLA_PIN,"06ff1f35a863f6bed5aa2ba8c53a6dff9f6ab244",9996,1248),
]
PLA_INPUTS=("bin/archive/field/resident_release.gfpak","bin/field/encount/new_huge_outbreak_group.bin","bin/field/encount/new_huge_outbreak_group_lottery.bin","bin/field/encount/new_huge_outbreak_lottery.bin","bin/field/encount/new_huge_outbreak_time_limit.bin","bin/field/encount/huge_outbreak.bin","bin/pokemon/data/poke_misc.bin","bin/message/English/script/place_name.tbl")

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,HERE/path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def decode(game,kind,raw):
    if game=="SV":
        m=module("sv_audit","upstream/SV/scripts/Audit-SV-PKHeX-Encounters.py")
        rows=m.read_table(kind,raw)
        if not rows:
            raise ValueError("empty or unsupported SV table")
        return [(r.get("area_index"),r.get("slot_index"),r["species_national"],r["form_raw"],r["level_min"] if kind=="wild" else r["level"],r["level_max"] if kind=="wild" else r["level"],r) for r in rows]
    if game=="ZA":
        if kind not in ("wild","hyperspace"):
            raise ValueError("unsupported ZA type")
        m=module("za_codec","upstream/ZA/scripts/encounters/za_pkl_codec.py")
        areas=m.read_pkl(raw)
        if m.write_pkl(areas)!=raw:
            raise ValueError("ZA byte roundtrip mismatch")
        return [(ai,si,r["Species"],r["Form"],r["LevelMin"],r["LevelMax"],{**r,"location_id":a["Location"],"shiny_raw":m.SHINY_CODES[r["Shiny"]]}) for ai,a in enumerate(areas) for si,r in enumerate(a["Slots"])]
    if game=="SWSH":
        from swsh_database_adapter import decode_swsh
        return decode_swsh(kind,raw)
    if game=="PLA":
        m=module("pla_codec","upstream/PLA/scripts/pla_encounter_pkl.py")
        areas=m.decode_pkl(raw)
        if m.encode_pkl(areas)!=raw:
            raise ValueError("PLA byte roundtrip mismatch")
        return [(ai,si,r["species"],r["form"],r["level_min"],r["level_max"],{**r,"locations":a["locations"],"area_type":a["type"]}) for ai,a in enumerate(areas) for si,r in enumerate(a["slots"])]
    raise ValueError("unsupported game")

def add_records(db,src,kind,rows,insert,j):
    for i,(a,s,species,form,lo,hi,props) in enumerate(rows):
        insert(db,"pkl_record",source_id=src,kind=kind,area_index=a,slot_index=s,record_index=i,species_national=species,form_raw=form,level_min=lo,level_max=hi,properties_json=j(props))

def add_references(db,pkhex,public,source,insert,j,safe_read):
    for game,kind,gen,name,pin,blob,size,count in REFS:
        path=f"PKHeX.Core/Resources/legality/wild/{gen}/encounter_{name}.pkl"
        if public:
            with urllib.request.urlopen(f"https://raw.githubusercontent.com/kwsch/PKHeX/{pin}/{path}",timeout=45) as r:
                raw=r.read(size+1)
        else:
            raw=safe_read(pkhex,path)
        meta=dict(game=game,repository="kwsch/PKHeX",commit=pin,path=path,git_blob=blob,bytes=size)
        edition=name.split("_")[0] if game=="SWSH" and name.startswith(("sw_","sh_")) else "shared"
        sid=source(db,meta,raw,"reference",edition)
        rows=decode(game,kind,raw)
        if len(rows)!=count:
            raise ValueError("reference count mismatch")
        add_records(db,sid,kind,rows,insert,j)

def generated(db,game,kind,name,raw,proof,scope,source,insert,j):
    # The generated output is not a tracked Git blob. Compute its content digest
    # but use a local receipt identity, never the reference revision.
    meta=dict(game=game,repository="local/"+game,commit=proof["receipt_sha256"],path=name,git_blob=digest(raw),bytes=len(raw))
    sid=source(db,meta,raw,"native_generated","shared")
    rows=decode(game,kind,raw)
    add_records(db,sid,kind,rows,insert,j)
    insert(db,"generation_evidence",source_id=sid,proof_scope=scope,proof_json=j(proof))
    return rows

def add_sv(db,folder,source_manifest,collision_manifest,source,insert,j):
    m=module("sv_attest","upstream/SV/scripts/Export-SV-Native-To-PKHeX-Database.py")
    proof=m.attest(folder,source_manifest,collision_manifest)
    build=folder/"native-encounter-build.json"
    proof["receipt_sha256"]=sha(build.read_bytes())
    products={r["name"]:r for r in json.loads(build.read_text("utf-8-sig"))["generated"]}
    # Recheck exact bytes actually imported against the prior build receipt.
    for kind,(name,_) in m.FILES.items():
        raw=(folder/name).read_bytes()
        if sha(raw).upper()!=products[name]["sha256"] or len(raw)!=products[name]["bytes"]:
            raise ValueError("generated output changed after attestation")
        generated(db,"SV",kind,name,raw,proof,"prior_native_build_manifest_consistency_only",source,insert,j)

def verify_pla(folder,root,manifest,safe_read):
    receipt=(folder/"native-export-evidence.json").read_bytes()
    p=json.loads(receipt)
    if p.get("status")!="GENERATED_NATIVE" or p.get("version")!="1.1.1" or p.get("game")!="PLA":
        raise ValueError("PLA native generation not attested")
    evidence=p["source_bytes"]
    if set(evidence)!=set(PLA_INPUTS):
        raise ValueError("PLA receipt source set mismatch")
    for relative in PLA_INPUTS:
        meta,=[r for r in manifest["payload_index"] if r["game"]=="PLA" and r["path"].endswith("/"+relative)]
        raw=safe_read(root,meta["path"])
        if len(raw)!=meta["bytes"] or digest(raw)!=meta["git_blob"] or len(raw)!=evidence[relative]["size_bytes"] or sha(raw)!=evidence[relative]["sha256"]:
            raise ValueError("PLA original input mismatch: "+relative)
    raw=(folder/"encounter_la.pkl").read_bytes()
    if len(raw)!=p["pkhex_mini_bytes"] or sha(raw)!=p["pkhex_mini_sha256"]:
        raise ValueError("PLA generated PKL mismatch")
    m=module("pla_check","upstream/PLA/scripts/pla_encounter_pkl.py")
    areas=m.decode_pkl(raw)
    counts=[sum(a["type"]==i for a in areas) for i in range(5)]
    if len(areas)!=p["area_records"] or sum(len(a["slots"]) for a in areas)!=p["slot_records"] or counts!=p["types"]:
        raise ValueError("PLA generated count mismatch")
    return raw,{"receipt_sha256":sha(receipt),"source_bytes":evidence,"native_receipt":p,"scope":"eight receipt-listed original inputs rehashed; export itself not rerun"}

def add_pla(db,folder,root,manifest,source,insert,j,safe_read):
    raw,proof=verify_pla(folder,root,manifest,safe_read)
    generated(db,"PLA","wild","encounter_la.pkl",raw,proof,"original_input_blob_and_receipt_consistency",source,insert,j)
