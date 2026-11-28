"""Pinned PKHeX metadata importer. No game assets are copied or published."""
import csv
import hashlib
import json
import re
import sqlite3
import struct
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from contextlib import closing
from pathlib import Path
from resourcehub.catalog import ROOT
from resourcehub.database import init_db
from resourcehub.mapping.pkhex_special import classify_special

PROJECTS = ("PKHeX.Drawing.PokeSprite", "PKHeX.Drawing.Misc", "PKHeX.WinForms")
EXTENSIONS = {".png", ".gif", ".bmp", ".jpg", ".jpeg", ".ico", ".webp", ".svg"}
FIELDS = {
    "files": ("path", "project", "sha256", "byte_size", "width", "height", "category"),
    "aliases": ("project", "resource_key", "path", "resx", "status"),
    "entities": ("kind", "id", "name", "namespace", "source"),
    "ball_items": ("ball_id", "item_id", "source"),
    "sprite_candidates": ("project", "resource_key", "species", "form", "gender", "shiny", "form_argument", "style", "suffix", "status"),
    "business_aliases": ("project", "resource_key", "kind", "id", "namespace", "variant", "status", "source"),
    "localization": ("category", "language", "entry_index", "text", "source"),
    "special_sprites": ("project", "resource_key", "kind", "species", "base_form_candidate", "shiny", "style", "status"),
    "issues": ("kind", "locator", "detail"),
    "source_files": ("path", "sha256"),
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read_text_table(path):
    data = path.read_bytes()
    # BOM-specific decoding; never silently discard or replace characters.
    try:
        if data.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
            return data.decode("utf-32")
        if data.startswith((b"\xff\xfe", b"\xfe\xff")):
            return data.decode("utf-16")
        return data.decode("utf-8-sig")
    except UnicodeError as exc:
        raise ValueError(f"unsupported text encoding: {path}") from exc

def read_enum(path, name):
    text = re.sub(r"//[^\n]*|/\*[\s\S]*?\*/", "", path.read_text(encoding="utf-8-sig"))
    match = re.search(r"\benum\s+" + re.escape(name) + r"\s*(?::\s*\w+)?\s*\{([^}]+)\}", text)
    if not match:
        raise ValueError(f"enum not found: {name}")
    result = {}
    value = -1
    for entry in match.group(1).split(","):
        entry = entry.strip()
        if not entry:
            continue
        m = re.fullmatch(r"(\w+)(?:\s*=\s*(-?\d+|0x[0-9a-fA-F]+))?", entry)
        if not m:
            raise ValueError(f"unsupported enum expression: {entry}")
        if m[2] is not None:
            value = int(m[2], 16 if m[2].startswith("0x") else 10)
        else:
            value += 1
        if m[1] != "MAX_COUNT":
            result[value] = m[1]
    return result

def classify(rel):
    p = rel.lower().split("/")
    for name, category in {
        "artwork items":"item", "big items":"item",
        "artwork pokemon sprites":"pokemon", "artwork shiny sprites":"pokemon",
        "big pokemon sprites":"pokemon", "big shiny sprites":"pokemon",
        "legends arceus sprites":"pokemon", "legends arceus shiny sprites":"pokemon",
        "pokemon sprite overlays":"overlay", "status":"status", "ball":"ball",
        "trainer sprites":"trainer", "box":"wallpaper", "donut":"donut",
        "flavor power":"flavor_power", "ribbons":"mark" if p[-1].startswith("ribbonmark") else "ribbon",
        "types":"type", "markings":"marking", "bag":"bag", "accents":"ui",
    }.items():
        if name in p:
            return category
    return "ui"

def png_size(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24 and data[12:16] == b"IHDR":
        return struct.unpack(">II", data[16:24])
    return None, None

def sprite_candidate(key):
    # Resource aliases, never physical filenames. Unrecognized special keys remain indexed.
    m = re.fullmatch(r"([abc])_(\d+)(?:_(\d+)([cp])?)?(f)?(?:_(\d+))?(s)?", key)
    if not m:
        return None
    style, species, form, suffix, female, argument, shiny = m.groups()
    return (int(species), int(form or 0), "female" if female else "default",
            int(bool(shiny)), int(argument) if argument is not None else None,
            style, suffix or "", "inferred")

def export(source, out, *, strict=False):
    source, out = Path(source).resolve(), Path(out).resolve()
    if out == source or source in out.parents:
        raise ValueError("output must be outside upstream checkout")
    lock = json.loads((ROOT / "catalog/upstreams.json").read_text())["pkhex"]
    actual = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if actual != lock["commit"]:
        raise ValueError(f"upstream commit mismatch: {actual}")
    if subprocess.check_output(["git", "-C", str(source), "status", "--porcelain", "--untracked-files=all"], text=True).strip():
        raise ValueError("upstream checkout must be clean")
    out.mkdir(parents=True, exist_ok=True)
    if (out / "pkhex_resources.sqlite").exists():
        raise FileExistsError("use a fresh output directory")
    rows = {name: [] for name in FIELDS}
    def add(table, *values):
        rows[table].append(dict(zip(FIELDS[table], values, strict=True)))
    evidence_seen = set()
    def evidence(path):
        rel = path.relative_to(source).as_posix()
        if rel not in evidence_seen:
            add("source_files", rel, sha(path.read_bytes()))
            evidence_seen.add(rel)
        return rel
    def issue(kind, locator, detail):
        add("issues", kind, locator, detail)
    files = {}
    for project in PROJECTS:
        directory = source / project / "Resources/img"
        if not directory.is_dir():
            raise FileNotFoundError(directory)
        for path in sorted(directory.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
                continue
            rel = path.relative_to(source).as_posix()
            data = path.read_bytes()
            width, height = png_size(data)
            if path.suffix.lower() == ".png" and (not width or not height):
                issue("invalid_png_header", rel, "missing or zero IHDR dimensions")
                width, height = None, None
            add("files", rel, project, sha(data), len(data), width, height, classify(rel))
            files[rel] = rows["files"][-1]
    enums = {}
    for kind, name, rel in [
        ("species","Species","PKHeX.Core/Game/Enums/Species.cs"),
        ("ball","Ball","PKHeX.Core/Game/Enums/Ball.cs"),
        ("type","MoveType","PKHeX.Core/Game/Enums/MoveType.cs"),
        ("ribbon","RibbonIndex","PKHeX.Core/Ribbons/RibbonIndex.cs")]:
        path = source / rel
        enums[kind] = read_enum(path, name)
        for number, label in enums[kind].items():
            entity_kind = "mark" if kind == "ribbon" and label.startswith("Mark") else kind
            add("entities", entity_kind, number, label, name, evidence(path))
    item_path = source / "PKHeX.Core/Resources/text/items/text_Items_en.txt"
    items = read_text_table(item_path).splitlines()
    for number, label in enumerate(items):
        add("entities", "item", number, label, "PKHeX.ModernItemIndex", evidence(item_path))
    strings = source / "PKHeX.Core/Game/GameStrings/GameStrings.cs"
    match = re.search(r"Items_Ball\s*=>\s*\[([\s\S]*?)\];", strings.read_text(encoding="utf-8-sig"))
    if not match:
        raise ValueError("Items_Ball not found")
    ball_items = [int(n) for n in re.findall(r"\d+", re.sub(r"//[^\n]*","",match[1]))]
    if len(ball_items) != len(enums["ball"]):
        raise ValueError("ball enum / item mapping length mismatch")
    for i, item in enumerate(ball_items):
        if i not in enums["ball"] or item >= len(items):
            raise ValueError("ball mapping out of range")
        add("ball_items", i, item, evidence(strings))
    for path in sorted((source / "PKHeX.Core/Resources/text").rglob("*.txt")):
        m = re.fullmatch(r"text_(Species|Items|ItemsG[123]|Moves|Abilities|Types|Forms|Ribbons|Wallpaper)_([a-zA-Z-]+)", path.stem, re.I)
        if not m:
            continue
        rel = evidence(path)
        for i, value in enumerate(read_text_table(path).splitlines()):
            add("localization", m[1].lower(), m[2], i, value, rel)
    rule_paths = [
        "PKHeX.Drawing.PokeSprite/Util/SpriteName.cs",
        "PKHeX.Drawing.PokeSprite/Builder/SpriteBuilder.cs",
        "PKHeX.Drawing.Misc/Util/RibbonSpriteUtil.cs",
        "PKHeX.Drawing.Misc/Util/WallpaperUtil.cs",
    ]
    for rel in rule_paths:
        evidence(source / rel)
    ribbon_keys = {"ribbon" + name.lower(): ("mark" if name.startswith("Mark") else "ribbon", i)
                   for i, name in enums["ribbon"].items()}
    seen_alias = set()
    bound = set()
    for project in PROJECTS:
        resx_files = sorted((source / project).rglob("*.resx"))
        if not resx_files:
            raise ValueError(f"no ResX: {project}")
        for resx in resx_files:
            for node in ET.parse(resx).getroot().findall("data"):
                value = node.findtext("value") or ""
                if "ResXFileRef" not in node.attrib.get("type",""):
                    continue
                target = value.split(";",1)[0].replace("\\","/")
                if Path(target).suffix.lower() not in EXTENSIONS:
                    continue
                p = (resx.parent / target).resolve()
                if source not in p.parents:
                    raise ValueError(f"resource escapes checkout: {target}")
                rel = p.relative_to(source).as_posix()
                key = node.attrib["name"]
                # Only Resources/img files are in scope. Other image references are reported.
                if rel not in files:
                    issue("missing_image" if not p.is_file() else "outside_image_scope", rel, key)
                    continue
                identity = (project, key)
                if identity in seen_alias:
                    issue("duplicate_alias", f"{project}:{key}", rel)
                    continue
                seen_alias.add(identity)
                bound.add(rel)
                add("aliases", project, key, rel, evidence(resx), "verified")
                if files[rel]["category"] == "pokemon":
                    special = classify_special(key)
                    candidate = sprite_candidate(key)
                    if special:
                        add("special_sprites", project, key, *special, "classified_key")
                    elif candidate and candidate[0] in enums["species"]:
                        add("sprite_candidates", project, key, *candidate)
                    else:
                        issue("special_sprite_key", key, rel)
                m = re.fullmatch(r"([ab])item_(\d+)", key)
                if m and int(m[2]) < len(items):
                    add("business_aliases", project, key, "item", int(m[2]), "PKHeX.ModernItemIndex", m[1], "verified", "SpriteUtil")
                m = re.fullmatch(r"_ball(\d+)", key)
                if m and int(m[1]) in enums["ball"]:
                    add("business_aliases", project, key, "ball", int(m[1]), "Ball", "", "verified", "SpriteName")
                if key in ribbon_keys:
                    kind, number = ribbon_keys[key]
                    add("business_aliases", project, key, kind, number, "RibbonIndex", "", "verified", "RibbonSpriteUtil")
                m = re.fullmatch(r"(gem_|type_icon_|type_icon_s_|type_wide_)(\d+)", key)
                if m and int(m[2]) in enums["type"]:
                    add("business_aliases", project, key, "type", int(m[2]), "MoveType", m[1], "inferred", "resource naming")
                m = re.fullmatch(r"box_wp(\d+)([a-z0-9]+)(_[a-z]+)?", key)
                if m:
                    add("business_aliases", project, key, "wallpaper", int(m[1])-1, m[2], m[3] or "", "inferred", "WallpaperUtil")
    for rel in sorted(set(files)-bound):
        issue("unbound_image", rel, "no scanned ResX alias")
    counts = Counter(r["sha256"] for r in rows["files"])
    # deterministic outputs; audit metadata only, not original images or text content in CI artifacts.
    dbpath = out / "pkhex_resources.sqlite"
    init_db(dbpath)
    with closing(sqlite3.connect(dbpath)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        src = "pkhex:" + actual
        db.execute("INSERT INTO source(id,uri,revision) VALUES (?,?,?)",(src,lock["repository"],actual))
        db.execute("INSERT INTO game_family VALUES ('PKHEX','PKHeX compatibility')")
        for r in rows["files"]:
            db.execute("INSERT OR IGNORE INTO asset VALUES (?,?,?,?,?,?)",
                       (r["sha256"],r["byte_size"],r["width"],r["height"],"image/"+Path(r["path"]).suffix[1:],r["path"]))
            db.execute("INSERT INTO asset_origin VALUES (?,?,?,?,?)",(r["path"],r["sha256"],src,r["path"],""))
        for r in rows["aliases"]:
            db.execute("INSERT INTO pkhex_alias VALUES (?,?,?,?)",(src,r["project"],r["resource_key"],r["path"]))
        for r in rows["entities"]:
            db.execute("INSERT INTO entity VALUES (?,?,?)",(f"pkhex:{r['namespace']}:{r['id']}",r["kind"],f"pkhex:{r['namespace']}:{r['id']}"))
        for name, fields in FIELDS.items():
            # Separate import facts preserve the upstream namespace; they are not canonical game mappings.
            db.execute("CREATE TABLE pkhex_"+name+" ("+",".join('"'+x+'"' for x in fields)+")")
            db.executemany("INSERT INTO pkhex_"+name+" VALUES ("+",".join("?" for _ in fields)+")",
                           [tuple(r[x] for x in fields) for r in rows[name]])
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("foreign key violation")
    for name, fields in FIELDS.items():
        for fmt in ("csv","json"):
            (out / fmt).mkdir(exist_ok=True)
        with (out / "csv" / (name+".csv")).open("w",encoding="utf-8",newline="") as handle:
            writer = csv.DictWriter(handle,fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows[name])
        (out / "json" / (name+".json")).write_text(json.dumps(rows[name],ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    report = {"source_commit":actual,"schema_version":1,"exporter_version":"0.3.0",
              "tables":{k:len(v) for k,v in rows.items()},
              "categories":dict(sorted(Counter(r["category"] for r in rows["files"]).items())),
              "unique_file_hashes":len(counts),"duplicate_file_count":sum(v-1 for v in counts.values()),
              "issues":dict(sorted(Counter(r["kind"] for r in rows["issues"]).items()))}
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    if strict and any(report["issues"].get(k) for k in ("missing_image","invalid_png_header","duplicate_alias")):
        raise ValueError("strict resource audit failed; inspect manifest and issues")
    return report
