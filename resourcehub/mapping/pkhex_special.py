"""Classify literal PKHeX ResX special keys, without inventing Form IDs."""
import re

def classify_special(key):
    if key == "b_0":
        return "empty_slot", None, None, None, "b"
    if key == "b_unknown":
        return "unknown", None, None, None, "b"
    m = re.fullmatch(r"([abc])_egg",key)
    if m:
        return "egg", None, None, None, m[1]
    m = re.fullmatch(r"([abc])_490_e",key)
    if m:
        return "manaphy_egg", 490, None, None, m[1]
    if key in ("b_249x","b_249xs"):
        return "shadow_lugia", 249, None, int(key.endswith("s")), "b"
    m = re.fullmatch(r"([abc])_(\d+)(?:_(\d+))?_gmax(s)?",key)
    if m:
        return "gigantamax",int(m[2]),int(m[3] or 0),int(bool(m[4])),m[1]
    return None

def special_or_candidate(key, candidate):
    # Explicit overlays and sentinels must take priority over generic numeric matching.
    special = classify_special(key)
    return ("special",special) if special else ("candidate",candidate(key))
