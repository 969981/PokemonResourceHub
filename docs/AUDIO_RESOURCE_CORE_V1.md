# AudioResourceCore V1 (local-only pilot)

## Scope and evidence

See catalog/audio_sources.json for eight upstream directory snapshots. Seven contain Wwise audio; Pokopia uses a different container and is not yet identified. Counts describe files, not unique tracks. BNK banks can contain events, metadata, full media or prefetch; a successful decode does not prove a complete music cue. The recorded revision is a declared upstream snapshot, not proof that arbitrary local input matches it.

## Local use

Use a lawfully obtained local checkout of the recorded source revision; pass the exact subtree listed in the catalog. Install vgmstream-cli and (for FLAC/Opus) FFmpeg separately; record executable versions in your run notes. No dependency is auto-downloaded.

```sh
python tools/import_audio_local.py --game LGPE --input /path/to/local/sound --out build/audio/LGPE
python tools/import_audio_local.py --game LGPE --input /path/to/local/sound --out build/audio/LGPE --convert --format flac
```

WAV, FLAC and Opus are optional local decoded outputs; WEM remains the original evidence. The decoder uses no-repeat playback (-i) and saves raw metadata plus parsed sample-rate/channel/loop fields where available; unknown values stay null. Content SHA256 determines output names, but each original source association remains separate. JSON and SQLite are generated together.

PCK and split .7z volumes are inventoried, not decoded by this pilot. Extract locally using 7-Zip and a version-appropriate Wwise package extractor (e.g. wwiser-utils QuickBMS script); retain the original package path and extraction index before importing derived WEM. Native package media-ID provenance adapter is still pending. Do not treat manually unpacked files as original loose WEM. HIRC/event graph, full vs prefetch media, music classification, layered music and native loop verification require further work.

## Rights and release

Current catalog/redistribution.json authorizes derived images and associated metadata only. No public sound payload, audio release, CI download of real audio or binary commit is enabled. Local generated artifacts go under ignored build/ or output/. Explicit audio redistribution rights and verified mappings are required before a publication workflow. Synthetic tests are safe for existing CI.

## Roadmap

- A01: inventory and local direct WEM / little-endian DIDX/DATA bank pilot (implemented, test pending).
- A02: verified split archive and PCK adapter, package lineage, complete vs prefetch evidence.
- A03: real local decode acceptance, audio duration, loop and hash verification; tool version capture.
- A04: native HIRC/event/cue mapping, music/cry/SFX categories, dynamic segments and game editions.
- A05: Pokopia container investigation and authorized publication review.
