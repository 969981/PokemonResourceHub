"""Local-only source selection and verified conversion for modern Wwise banks."""
import copy
import hashlib
import io
import tempfile
from pathlib import Path
if __package__:
    from .audio_media_evidence import Slice
    from .import_audio_local import bank_media, decode, sha256
    from .audio_conversion_cache import FIELDS, fingerprint, reuse, store
else:
    from audio_media_evidence import Slice
    from import_audio_local import bank_media, decode, sha256
    from audio_conversion_cache import FIELDS, fingerprint, reuse, store


def select(row, version):
    """Select bytes, not runtime bank/language precedence."""
    modes = row["stream_types"]
    if version not in (128, 135, 145) or len(modes) != 1 or modes[0] not in (0, 1, 2):
        return None, "unsupported_or_mixed_stream_modes"
    mode = modes[0]
    candidates = row["payload_evidence"]
    full = [c for c in candidates if c["completeness"] == "full_riff_candidate"]
    eligible = [c for c in full if c["origin"] == ("bank_didx_data" if mode == 0 else "package_stream")]
    if not eligible:
        return None, "missing_complete_expected_origin"
    if len({c["media_sha256"] for c in full}) != 1:
        return None, "distinct_full_riff_candidates"
    partial = [c for c in candidates if c["completeness"] != "full_riff_candidate"]
    if any(mode != 1 or c["origin"] != "bank_didx_data" or
           c["completeness"] != "truncated_riff_prefetch_possible" for c in partial):
        return None, "incomplete_or_unverified_candidates"
    # Stable representative of identical complete bytes, not a language preference.
    chosen = min(eligible, key=lambda c: (c.get("package", ""), c.get("language_id", 0), c.get("offset", 0)))
    return chosen, "prefetch_prefix_check_required" if partial else "identical_bytes" if len(full) > 1 else "unique_expected_origin"


def prefix_matches(stream, partial):
    """Compare exact prefix bytes by hash; mismatches stay unresolved."""
    if partial["size"] >= stream.size:
        return False
    stream.seek(0)
    left = partial["size"]
    digest = hashlib.sha256()
    while left:
        data = stream.read(min(left, 1024*1024))
        if not data:
            return False
        digest.update(data)
        left -= len(data)
    stream.seek(0)
    return digest.hexdigest() == partial["media_sha256"]


def process(rows, version, bank_data, paths, out, convert=False, fmt="flac",
            resume=False, decoder="vgmstream-cli", ffmpeg="ffmpeg", ffprobe="ffprobe"):
    if resume and not convert:
        raise ValueError("resume requires conversion")
    wanted = {int(r["media_id"]) for r in rows if 0 in r["stream_types"]}
    embedded = {mid: payload for mid, payload in bank_media(bank_data) if mid in wanted}
    signature = fingerprint(decoder, ffmpeg, ffprobe) if resume else None
    completed = {}
    for row in rows:
        chosen, reason = select(row, version)
        row["selection_reason"] = reason
        if chosen is None:
            row["status"] = "unresolved_payload"
            continue
        try:
            with tempfile.TemporaryDirectory(dir=out) as td:
                wem = Path(td)/"source.wem"
                if chosen["origin"] == "bank_didx_data":
                    wem.write_bytes(embedded[int(row["media_id"])])
                else:
                    with paths[chosen["package"]].open("rb") as f:
                        stream = Slice(f, chosen["offset"], chosen["size"])
                        if reason == "prefetch_prefix_check_required":
                            partial = [c for c in row["payload_evidence"] if c["completeness"] != "full_riff_candidate"]
                            if not all(prefix_matches(stream, c) for c in partial):
                                row.update(status="unresolved_payload", selection_reason="prefetch_prefix_mismatch")
                                continue
                            row["selection_reason"] = "prefetch_exact_prefix_verified"
                        with wem.open("wb") as dst:
                            while block := stream.read(1024*1024):
                                dst.write(block)
                digest = sha256(wem)
                if digest != chosen["media_sha256"] or wem.stat().st_size != chosen["size"]:
                    raise ValueError("selected media changed after audit")
                row.update(selected_payload=chosen, media_sha256=digest,
                           wem_header=chosen["wem_header"], status="container_verified")
                if not convert:
                    continue
                previous = completed.get(digest)
                if previous is not None:
                    target = out/previous["output"]
                    if target.is_file() and sha256(target) == previous["output_sha256"]:
                        row.update(copy.deepcopy(previous), status="decoded", conversion_cache="same_run_verified_hit")
                        continue
                if resume and reuse(out, row, fmt, signature, ffmpeg, ffprobe):
                    pass
                else:
                    decode(wem, row, out, decoder, ffmpeg, fmt, ffprobe)
                    if resume and row["status"] == "decoded":
                        store(out, row, fmt, signature)
                if row["status"] == "decoded":
                    completed[digest] = copy.deepcopy({k: row[k] for k in FIELDS if k in row})
        except (OSError, ValueError, KeyError) as exc:
            row.update(status="payload_failed", error=str(exc))
    return dict(unique_decoded_hashes=len(completed),
                same_run_reuse=sum(r.get("conversion_cache") == "same_run_verified_hit" for r in rows),
                persistent_reuse=sum(r.get("conversion_cache") == "verified_hit" for r in rows))
