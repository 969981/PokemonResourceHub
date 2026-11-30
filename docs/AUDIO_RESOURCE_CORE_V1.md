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

## V1.1 — package and HIRC indexing

The local importer now reads modern little-endian AKPK table layouts (20/24-byte entries), retaining section, numeric media/language ID, offset, block size, size and original package hash. Direct packages are streamed through temporary files and can be decoded with the existing local conversion option. Embedded banks inside packages expose HIRC metadata; nested DIDX extraction remains pending. Unrecognized variants fail visibly rather than signature-carving. Split .7z volumes still require local reconstruction with 7-Zip; pass the restored PCK in the matching local subtree and retain the original volume manifest independently. A restored file is not proof of the original checkout revision.

HIRC indexing records object IDs/types and offsets; for observed versions 128/135/145, the exact one-byte event action count and corresponding u32 IDs are checked against locally present Action objects. Action targets, music segment/track source links, external banks and runtime state selection remain unresolved. See catalog/audio_bgm_audit.json for actual byte-derived counts. HOME uses ordinary sound objects in its sampled BGM bank. The SV/ZA 56-byte LooseMedia package is empty; large Stream packages have not been tested here. No raw music data is committed.

Format references: https://github.com/bnnm/wwiser-utils/blob/master/scripts/wwise_pck_extractor.bms and https://github.com/bnnm/wwiser/blob/master/doc/WWISER.md . The implementation is independent Python code, not a copy of the extractor.

## V1.2 — local split archive reconstruction

Add --unpack --sevenzip /path/to/7z to recover .pck.7z.001 or .bnk.7z.001 groups with 7-Zip. Parts must be contiguous, nonempty and consistently sized. The single expected member is selected from the technical listing, tested with 7z t and streamed to a controlled temporary path. The extracted byte count is checked against the listing and a 16 GiB ceiling. No archive path is written directly to the filesystem. All original volume paths, SHA256 values and sizes, archive member name and reconstructed file SHA256 are retained on each resulting package/bank row.

Do not pass a source directory containing both reconstructed and split representations of the same file. 7-Zip is optional for inventory and required for --unpack. A missing executable or incomplete archive is reported as archive_failed. Real game archives have not been executed; synthetic tests include an actual split archive when 7-Zip is available.

Example:
```sh
python tools/import_audio_local.py --game HOME --input /path/to/local/sound --out build/audio/HOME --convert --format flac
python tools/import_audio_local.py --game ZA --input /path/to/local/audio/wwise --out build/audio/ZA --unpack --convert --format opus
```

This remains local-only. No game audio is downloaded or published by CI.

## V1.3 — direct event/action/sound references

For bank versions 128/135/145, parse Action's u16 action type, u32 target and target flags, and Sound's plugin, stream type, source ID, in-memory media size and source flags. Only codec-plugin sources are eligible for direct media lookup. Emit a direct play edge for a locally unambiguous Event -> 0x0403 Play -> non-bus Sound -> Media ID; never turn Stop into a play edge or equate source ID with an event ID. Unsupported layouts remain unresolved. Presence in a package and full audio decoding are separate acceptance gates.

Actual HOME BGM bank evidence is in catalog/audio_home_direct_play.json: 18 events, 35 event-action references, 9 play actions and 8 distinct streamed source IDs. No cue names or package payload membership verified. Further work: music-track source arrays, dynamic segments, actor-mixer children, cross-bank resolution, names and native loops. See wwiser's wparser.py (CAkBankMgr__LoadSource and CAkAction__SetInitialValues) and wdefs.py for version layout references.

## V1.4 — music track source and playlist prefix
Observed bank versions 128, 135 and 145 use a one-byte flags field, u32 source count, modern 14-byte codec-source records and a u32 playlist count. Clip records are 40 bytes (v128) or 44 bytes (v135/145; extra event ID). Four doubles preserve original play-at, begin trim, end trim and source duration in milliseconds, including negative offsets; this is not a decoded loop point or final rendered track duration. Non-codec layouts and nonfinite numbers are rejected rather than guessed. Clip automation count is recorded but the automation payload, segment markers and dynamic graph remain unparsed. Event-only clips remain references, never media files. See catalog/audio_music_track_audit.json for independent real-byte audit across five banks: 1603 track prefixes, 2952 playlist items, 1349 event references and zero unclassified source references. Source IDs are local to a bank/game context; no cross-game merge on ID alone.

## V1.5 — Music Segment suffix candidates
A bounded candidate locator checks local Music Track child IDs, meter data, stinger record lengths, duration, marker framing (length-prefixed in v128/135, NUL-terminated in v145), observed entry/exit marker IDs and exact object end. Reject zero or multiple candidate offsets. The preceding parameter node remains unparsed, so the returned status is unique_suffix_candidate, not full segment verification. Meter override preserves raw 0/1/255; six actual SWSH objects use 255. Marker names preserve exact bytes as hex. Catalog/audio_music_segment_audit.json records independent actual-bank audit across 1816 segment objects, 1603 child references and 4369 markers. Zero-child segments do not prove silence, and entry/exit cues are not automatically PCM loop points. References: wwiser parser CAkMusicNode__SetMusicNodeParams and CAkMusicSegment__SetInitialValues. No game audio copied.

## V1.6 — playlist and switch suffix candidates
Modern playlist records use 30-byte preorder nodes. The parser validates declared count, child arity, local Segment IDs, observed mode ranges and exact record end. Modern switch trees use 12-byte indexed nodes with group arguments and weight/probability. The candidate parser preserves raw union values, checks every tree node is visited exactly once and distinguishes local music targets from unresolved targets. Two single-zero-segment roots and 22 zero-depth roots (raw key 0/target 1) are kept as separate candidates without assuming runtime meaning. Actual byte audit: 872 playlists (870 regular), 145 switches (123 regular), 1707 regular segment leaves, 1273 local music target leaves, seven unresolved target leaves. The preceding transition/parameter node is not yet parsed. Candidate status does not certify native runtime behavior. See catalog/audio_music_container_audit.json.

## V1.7 — transition suffix and bank-local graph
The transition rule locator uses known playlist/switch boundaries, variable source/destination lists, versioned fade and sync fields and optional 30-byte transition objects. Ambiguities may be resolved only with a unique preceding local-child/meter/stinger anchor; all other ambiguities remain unresolved. Independent original byte audit: 1017 container rule blocks, 2597 rules, 27 transition objects. ZA containers 613864064 and 576114002 require anchors. See catalog/audio_music_transition_audit.json. The typed music_graph in each bank index separates object IDs from media IDs, playback targets from control actions, candidate relations from parsed references and missing payloads from proven presence. Clip event references are retained as separate edges. This is a bank-local graph, not a cross-bank resolver, deterministic playback planner or audio renderer.

## V1.8 — scoped music graph and SQLite
The local importer now writes music_graph.json and six normalized SQLite tables: music_bank, music_object, music_media, music_edge, music_edge_media and music_reachability. Local unique object targets take priority; cross-bank candidates are restricted to the same game/version/repository/revision, with ambiguous or wrong-type references kept unresolved. Media IDs and object IDs are separate namespaces. Media matches are inventory candidates, not validated complete streams; language variants and prefetch still need resolution. Traversal is cycle-safe and gives possible reachability, not a runtime playlist. Independent original-bank audit in catalog/audio_music_reachability_audit.json records 1684 events, 539 reaching media, 1078/1088 per-bank media IDs reachable, and all 1349 Clip Event refs local. Transition object playback edges are not included. No game audio is uploaded.

## V1.9 — name hashes and actual loose-file evidence
LA's original bgm_transition_override.bin provides 42 distinct names matching BGM event IDs through lowercase ASCII FNV-1. The string scan is evidence only, not a complete FlatBuffer decode. LGPE's two BGM banks declare 135 distinct media IDs, all matching original loose WEM paths in the pinned tree; four actual file headers were inspected, all RIFF/WAVE 0x3039 stereo 48 kHz. This is not a successful decode or a claim of complete audio. The local importer now records RIFF header evidence for loose WEMs, retaining unresolved containers without guessing their codec. See catalog/audio_name_media_audit.json. No original audio uploaded.

## V2.0 — conversion acceptance
Every decoded output is now checked by FFprobe and a full streaming FFmpeg PCM16 decode before promotion to the destination. WAV/FLAC must match decoder PCM sample rate, channels, sample count and SHA256 exactly; Opus is lossy and must retain channels and duration (within 2 ms) at 48 kHz. Decoder metadata, if present, must match the WAV PCM. --ffprobe selects the probe executable. Synthetic CI installs the pinned official vgmstream r2168 Linux release with SHA256 verification and runs real decoder/encoder tests using generated PCM WEM fixtures only. Independent local FFmpeg sine-wave conversion evidence is in catalog/audio_conversion_audit.json. This is not an actual LGPE OpusNX decode: local vgmstream download unavailable and original game audio has not been transferred or published. The full original media conversion remains pending.

## V2.1 — pinned BGM-only conversion
The LGPE allowlist records 135 unique original loose WEM paths, 196120696 bytes in total, size and Git blob SHA1 at the pinned upstream revision. All 66 Event-bank sources are also in the Common bank. Use a local lawful source checkout; no game audio is fetched or published by the tool or CI. The standalone command preflights every expected path, exact blob hash and RIFF framing before converting anything. It excludes unlisted effects and embedded prefetch data. Source hash is checked again immediately before each conversion; result statuses and output hashes are retained in bgm_conversion.json. Loop bounds reported by the decoder are checked against decoded sample count and retained in the manifest in source PCM sample units; no loop tags or runtime transition behavior are claimed. Missing loop metadata is explicitly not_reported. The underlying V2.0 synthetic decoder CI completed 32/32 tests including actual vgmstream and FFmpeg; LGPE original payload decode remains pending.

```sh
python tools/convert_bgm_allowlist.py --input /path/to/LGPE/bin/sound --out build/lgpe-bgm
python tools/convert_bgm_allowlist.py --input /path/to/LGPE/bin/sound --out build/lgpe-bgm --convert --format flac
```

## V2.2 — Actions conversion gates
The existing hosted synthetic workflow exercises a generated OpusNX (0x3039) fixture by reframing locally encoded Ogg Opus packets into Switch packet framing; no game source bytes are used. The new audio-original-local.yml workflow is manual dispatch only, restricted to private repositories, with a dedicated isolated Linux runner labelled audio-local and the original-audio-local environment. Set LGPE_AUDIO_ROOT to the lawful local bin/sound subtree and LGPE_AUDIO_OUTPUT_ROOT to an existing separate local directory; install Python 3, vgmstream, FFmpeg and FFprobe on the runner. Do not connect a persistent runner to a public repository with untrusted PR workflows. Configure environment approval and restrict branch access in the controlled private mirror. The workflow does not fetch game audio or upload artifacts; only aggregate result counts go to the job summary. By default it preflights; explicitly select convert=true to convert. GitHub requires workflow_dispatch definitions to exist on the default branch before dispatch; this PR does not change main. The original 135-file run is pending runner setup and permission scope, not claimed complete.

## V2.3 — FLAC loop roundtrip and batch acceptance summary
The V2.2 hosted synthetic workflow actually passed 35 tests including generated Switch OpusNX decoding and FLAC/Opus conversion (run 46356675587, job 141642297906), plus four repeated archive tests. V2.3 writes LOOPSTART, LOOPEND and LOOPLENGTH FLAC Vorbis comments only for decoder-reported loop bounds, checks those bounds against the decoded PCM, and reads tags back via FFprobe before promoting the output. Loop end uses exclusive sample units. WAV and Opus remain manifest-only; no claim of automatic looping in players. A synthetic RIFF smpl-loop fixture checks inclusive-to-exclusive conversion and exact PCM. Reports now summarize decoded entries, output hash cardinality (not deletion of logical mappings), validated loops/tags, exact PCM and total duration. Original game decode remains pending authorized execution; no audio is uploaded.

## V2.4 — validated local resume
V2.3 passed 37 audio tests including actual FLAC loop-tag roundtrip (run 46356938425). The BGM converter now offers --resume, off by default. Each successful file receives a local cache sidecar keyed by input SHA256, output format, converter module hashes and executable hashes (FFmpeg/FFprobe version evidence included). Reuse checks the exact output hash, full PCM summary and FLAC loop tags. Missing or changed outputs, stale converter fingerprints and invalid sidecars trigger fresh conversion. Distinct formats remain separate and logical IDs are retained. The cache is intended for trusted local storage, not an adversarially modified manifest or proof of identical dynamically loaded libraries. The dedicated private runner workflow can opt into a stable output directory per format; no public artifact uploads. A real generated PCM WEM test exercises cache hit, format separation, signature invalidation and output corruption. Original game audio conversion remains blocked by runner/authorization setup.

## V2.5 — BDSP native name catalog
The V2.4 synthetic workflow passed 38 tests including actual conversion-cache reuse (run 46357371677). BDSP v1.3.0 has 3241 loose WEM, 696 BNK, a 24561004-byte Delphis_Main.bnk and a generated Wwise_IDs.h. The full header was read by blob SHA; 24278 Event constants, nine explicitly BGM-named events and four BGM state groups (263 state constants, including NONE/silence). Init.bnk reports Wwise version 135; the main bank was not available through the file interface and is not claimed parsed. The generated header is name evidence, not a music allowlist. The local parser can verify the pinned header SHA and extract scoped names. See catalog/audio_bdsp_name_audit.json. Actual state-to-WEM mapping and original game conversion remain pending.

## V2.6 — BDSP global-state and explicit state-path candidates
Actual pinned Init.bnk STMG prefix: 26 state groups, four custom transitions overall; all four named BGM groups found and default transition time zero. BGM_FIELD contains a 1000 ms directed rule. See catalog/audio_bdsp_global_state_audit.json. The new local command verifies both pinned Init.bnk and Delphis_Main.bnk blobs, then traces explicitly named State-type tree arguments reachable from named PLAY events. It retains conditions, nested-switch uncertainty and missing edges; no wildcard/weight/default runtime simulation, no filename-based music allowlist, no cross-bank guessing. Main bank could not be read by connector (binary UTF-8 rejection). Generated fixtures test the STMG prefix, state paths and duplicate rejection. Run locally: python tools/audio_bdsp_state_paths.py --input /path/to/GeneratedSoundBanks/Switch --out build/bdsp-state. No original audio is fetched by public CI.

## V2.7 — DSPLAYER and pinned loose inventory
V2.6 audio synthetic and Bootstrap CI passed. The actual Wwise_IDs.h and Init.bnk confirm DSPLAYER group 240095653, DS_OFF 1459857016, DS_ON 396200994, NONE 748895195, and DSPLAYER_OFF/ON event constants. STMG default is 1000 ms with zero custom transitions. The event actions and actual music selection are not yet verified. The state-path resolver now retains explicit named mode conditions (including mode-only paths), per-BGM-group unmatched names, and compares candidate media IDs to a pinned inventory of 3241 numeric loose WEM paths, sizes and Git blob hashes. Inventory matches are not a verified BGM allowlist or evidence of a complete playable stream; absent loose IDs may be embedded. No raw audio is uploaded. Main-bank read and original decoding remain pending.

## V2.8 — unified metadata and BDSP local Actions audit
The metadata-only catalog combines the eight pinned source scopes with 135 LGPE BGM-declared entries and 3241 unclassified BDSP loose WEM entries (3376 scoped paths). It exports JSON and SQLite with foreign-key validation, without changing source or payload classifications. Run python tools/audio_resource_catalog.py --out build/music-resource-catalog. Hosted synthetic CI builds it from metadata. The separate audio-bdsp-local.yml workflow runs the pinned BDSP state-path tool only in a controlled private mirror on a dedicated audio-local runner. Set BDSP_AUDIO_ROOT and BDSP_AUDIO_OUTPUT_ROOT in the protected environment. It writes the detailed report locally, exposes aggregate counts only, and does not fetch or publish game audio. Main bank actual parse remains pending runner configuration; default branch unchanged.

## V2.9 — pinned BGM package audit
V2.8 passed 43 audio tests and actual metadata generation (3376 rows, run 46359232753). The new registry pins HOME Stream.pck (65475933 bytes) and ten SWSH Stream.pck.7z volumes (940169127 bytes) with exact Git blobs and BGM bank blobs. The local audio_bgm_package.py tool verifies every source before recovery, parses AKPK tables and selects only codec media declared in the BGM bank. It preserves stream modes, language candidates, source offsets and hashes, checks RIFF framing, and optionally converts locally. Ambiguous and absent streams remain unresolved, including possible embedded media; no runtime or full song count implied. Synthetic tests cover selective extraction and ambiguity. Run locally: python tools/audio_bgm_package.py --game HOME --input /path/to/bin/sound --out build/home-bgm (add --convert for actual local conversion). SWSH requires all ten volumes and 7z. No original PCK payload has been read or restored in this run; no public artifact upload.

## V3.0 — multi-package BGM selection
V2.9 passed 45 audio tests and four archive retests (run 46359844587). New audio_multi_packages.json pins 5 game scopes, 12 package groups, 55 archive volumes and 5 direct packages including four known 56-byte placeholders. The local multi-package tool verifies all pinned inputs before recovery, reconstructs archives into temporary local directories, indexes every package and resolves candidate stream IDs globally. Multiple matches across packages or languages stay ambiguous; no base/DLC precedence is guessed. Only globally unique candidates are extracted, validated and optionally converted. Unresolved or embedded media are not counted as successful. All original PCK payload extraction remains pending; public CI uses synthetic inputs and the metadata registry only. Local usage: python tools/audio_multi_packages.py --game ZA --input /path/to/audio/wwise --out build/za-bgm --convert --format flac.
