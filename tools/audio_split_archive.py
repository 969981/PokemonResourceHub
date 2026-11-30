"""Recover single-file modern Wwise archives without extracting paths."""
import re
import subprocess
from pathlib import Path, PurePosixPath

PART = re.compile(r"(?i)^(.+\.(?:pck|bnk))\.7z\.(\d{3,})$")

def split_groups(paths):
    groups = {}
    for path in paths:
        match = PART.fullmatch(path.name)
        if match:
            key = path.with_name(match.group(1))
            groups.setdefault(key, []).append((int(match.group(2)), path))
    return {key: sorted(parts) for key, parts in groups.items()}

def validate_parts(parts):
    if not parts or [i for i, _ in parts] != list(range(1, len(parts) + 1)):
        raise ValueError("missing or duplicate archive volume")
    if any(not p.is_file() or p.is_symlink() or not p.stat().st_size for _, p in parts):
        raise ValueError("missing, empty or symlink archive volume")
    if len(parts) > 1:
        first_size = parts[0][1].stat().st_size
        if any(p.stat().st_size != first_size for _, p in parts[:-1]):
            raise ValueError("inconsistent non-final archive volume size")
        if parts[-1][1].stat().st_size > first_size:
            raise ValueError("oversized final archive volume")

def parse_listing(text, expected):
    """Parse 7z -slt -ba member metadata; allow only one expected file."""
    records = []
    fields = {}
    for line in text.splitlines() + [""]:
        if not line.strip():
            if fields:
                records.append(fields)
                fields = {}
        elif " = " in line:
            key, value = line.split(" = ", 1)
            fields[key] = value
    files = []
    for record in records:
        if "Path" not in record:
            continue
        name = record["Path"].replace("\\", "/")
        p = PurePosixPath(name)
        if (p.is_absolute() or ".." in p.parts or ":" in name
                or "*" in name or "?" in name or name.startswith("-")):
            raise ValueError("unsafe archive member name")
        if record.get("Folder") == "+" or record.get("Attributes", "").startswith("D"):
            continue
        if record.get("Symbolic Link") or record.get("Hard Link"):
            raise ValueError("linked archive member")
        if p.name != expected or not record.get("Size", "").isdigit():
            raise ValueError("unexpected archive member")
        files.append((record["Path"], int(record["Size"])))
    if len(files) != 1 or not files[0][1]:
        raise ValueError("expected exactly one nonempty media member")
    return files[0]

def recover(parts, expected, target, sevenzip="7z", max_bytes=16 * 1024**3):
    validate_parts(parts)
    first = parts[0][1].resolve()
    args = [sevenzip, "l", "-slt", "-ba", "-sccUTF-8", "--", str(first)]
    listing = subprocess.run(args, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", check=True)
    member, size = parse_listing(listing.stdout, expected)
    if size > max_bytes:
        raise ValueError("archive member exceeds configured size limit")
    subprocess.run([sevenzip, "t", "-bd", "--", str(first)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True)
    # Only write to our chosen temporary file; no member path is extracted.
    args = [sevenzip, "x", "-so", "-bd", "-spd", "--", str(first), member]
    with target.open("wb") as out, subprocess.Popen(
            args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        written = 0
        try:
            while True:
                block = proc.stdout.read(1024 * 1024)
                if not block:
                    break
                written += len(block)
                if written > size:
                    raise ValueError("archive output exceeded declared size")
                out.write(block)
            if proc.wait() or written != size:
                raise ValueError("archive extraction failed or size mismatch")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
    return {"member": member, "size": size}
