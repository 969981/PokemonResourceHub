"""Pinned flat PCNY and Pokewalker reference records (not native ROM data)."""
import struct
from early_pkl_adapter import PIN
import urllib.request

REFS = (
    (3, "pcny", "pcny_gift", "40d3c5b21a49e5c20f3bbe8b07d8c81562bfd3f4", 600, 50),
    (4, "walker4", "pokewalker", "3ec2bade672a1995f58d96a62c46fa911d2a5113", 1944, 162),
)
DISTRIBUTIONS = ("Evolution","Dragon","Monster","Halloween","EXDragon","UnknownSpring","Colosseum","Box","BabyTrade","SlitherSwim","AncientAliens","Sixth")
COURSES = ("RefreshingField","NoisyForest","RuggedRoad","BeautifulBeach","SuburbanArea","DimCave","BlueLake","TownOutskirts","HoennField","WarmBeach","VolcanoPath","Treehouse","ScaryCave","SinnohField","IcyMountainRoad","BigForest","WhiteLake","StormyBeach","Resort","QuietCave","BeyondTheSea","NightSkysEdge","YellowForest","Rally","Sightseeing","WinnersPath","AmityMeadow")
RECORD = struct.Struct("<HBB4H")

def decode(raw, kind):
    if kind not in ("pcny_gift", "pokewalker"):
        raise ValueError("unknown flat reference kind")
    if not raw or len(raw) % RECORD.size or (kind == "pokewalker" and len(raw) != 162 * RECORD.size):
        raise ValueError("invalid flat reference length")
    result = []
    for species, level, field, *moves in RECORD.iter_unpack(raw):
        if not 1 <= species <= (386 if kind == "pcny_gift" else 493) or not 1 <= level <= 100 or not moves[0]:
            raise ValueError("invalid species, level or first move")
        if not 0 <= field < (len(DISTRIBUTIONS) if kind == "pcny_gift" else 3):
            raise ValueError("invalid flat reference field")
        result.append((species, level, field, *moves))
    return result

def encode(records):
    return b"".join(RECORD.pack(*r) for r in records)

def rows(raw, kind):
    records = decode(raw, kind)
    if encode(records) != raw:
        raise ValueError("flat reference byte replay mismatch")
    result = []
    for i, (species, level, field, *moves) in enumerate(records):
        props = dict(moves=moves, form_evidence="reader_constant_not_encoded", raw_record_hex=raw[i*12:(i+1)*12].hex(), evidence="pinned_reference")
        if kind == "pcny_gift":
            props.update(distribution_raw=field, distribution_name=DISTRIBUTIONS[field], game_version="RS", location_id=255, shiny_policy="Never", fixed_ball="Poke", is_egg=False)
            area, slot = None, None
        else:
            area, slot = divmod(i, 6)
            props.update(course_id=area, course_name=COURSES[area], course_slot=slot, gender_raw=field, game_version="HGSS", shiny_policy="Never", fixed_ball="Poke", is_egg=False)
        result.append((area, slot, species, 0, level, level, props))
    return result

def add_special(db, pkhex, public, source, insert, j, safe_read, add_records):
    for g, name, kind, blob, size, count in REFS:
        path = f"PKHeX.Core/Resources/legality/wild/Gen{g}/encounter_{name}.pkl"
        if public:
            with urllib.request.urlopen(f"https://raw.githubusercontent.com/kwsch/PKHeX/{PIN}/{path}", timeout=45) as r:
                raw = r.read(size + 1)
        else:
            raw = safe_read(pkhex, path)
        sid = source(db, dict(game=f"Gen{g}", repository="kwsch/PKHeX", commit=PIN, path=path, git_blob=blob, bytes=size), raw, "reference", name)
        data = rows(raw, kind)
        if len(data) != count:
            raise ValueError("special reference count mismatch")
        add_records(db, sid, kind, data, insert, j)
