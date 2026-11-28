"""Game catalog loading and validation."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def load_catalog(path=None):
    return json.loads(Path(path or ROOT / "catalog/games.json").read_text(encoding="utf-8"))

def validate_catalog(catalog):
    if catalog.get("schema_version") != 1:
        raise ValueError("unsupported catalog schema")
    seen = set()
    for game in catalog["games"]:
        if not game["id"] or game["id"] in seen:
            raise ValueError("duplicate or empty game ID: " + game["id"])
        seen.add(game["id"])
        if not game["editions"] or len(set(game["editions"])) != len(game["editions"]) or not game["platforms"]:
            raise ValueError("invalid editions/platforms: " + game["id"])
        if game["status"] not in ("planned", "scaffold", "verified"):
            raise ValueError("invalid status")
    return len(seen)
