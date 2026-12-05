"""Read the two indexed BDSP Unity candidates; inventory actual object metadata."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

def run(source, output):
    import UnityPy
    source, output = Path(source).resolve(), Path(output).resolve()
    if output.exists() or HERE.parent in (output, *output.parents) or source in (output, *output.parents):
        raise ValueError("output must be new and outside Hub/source")
    m = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    entries = [r for r in m["payload_index"] if r["game"] == "BDSP" and r["kind"] == "native_container_candidate"]
    if len(entries) != 2:
        raise ValueError("expected two candidate containers")
    report = []
    errors = 0
    for row in entries:
        p = (source / row["path"]).resolve()
        if source not in p.parents:
            raise ValueError("unsafe source path")
        data = p.read_bytes()
        blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if blob != row["git_blob"] or len(data) != row["bytes"]:
            raise ValueError("source blob mismatch")
        rec = {"source": row, "sha256": hashlib.sha256(data).hexdigest(), "objects": []}
        try:
            env = UnityPy.load(str(p))
            for obj in env.objects:
                o = {"serialized_file": str(obj.assets_file.name), "path_id": obj.path_id, "type": obj.type.name, "status": "indexed"}
                try:
                    if obj.type.name in ("MonoBehaviour", "MonoScript", "AssetBundle"):
                        d = obj.read_typetree()
                        if not isinstance(d, dict):
                            raise ValueError("expected object mapping")
                        o.update(name=d.get("m_Name"), fields=sorted(d), status="parsed_typetree")
                    else:
                        o["name"] = obj.peek_name()
                except Exception as exc:
                    o.update(status="decode_error", error=repr(exc))
                    errors += 1
                rec["objects"].append(o)
            rec["status"] = "indexed" if rec["objects"] else "empty_container"
            if not rec["objects"]:
                errors += 1
        except Exception as exc:
            rec.update(status="load_error", error=repr(exc))
            errors += 1
        report.append(rec)
    with output.open("x", encoding="utf-8") as f:
        json.dump({"schema": 1, "unitypy_version": importlib.metadata.version("UnityPy"), "errors": errors, "containers": report}, f, indent=2)
        f.write("\n")
    return errors

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    raise SystemExit(int(run(a.source, a.output) != 0))
