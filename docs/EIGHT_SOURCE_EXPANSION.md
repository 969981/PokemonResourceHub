# HUB-077–087: eight-source expansion contract

## Accepted baseline
CI 46105838400 completed both preflight and full; artifact 15247158557.
Snapshot c0addc5840a3cf21c9199ecb6ee1c9ea718189c0: 63,912 image paths,
32,478 unique SHA256 contents, 138,441 lookups, 324 new verified PKHeX crosswalks.
16 Python tests and .NET smoke passed. NU1903 SQLitePCLRaw.lib.e_sqlite3 2.1.11
remains a release blocker. Do not modify this baseline or merge stacked PRs automatically.

## HOME (HUB-077)
Pinned source 624659f07ac7b9bd0c35e1bfb99badb2a07ff7b7.
The delta importer compares full paths and hashes, rejects baseline drift,
preserves logical aliases, and stages only new unique bytes when explicitly
requested locally. Archive path evidence is not a verified business ID.
Owner confirmed redistribution permission on 2026-11-28. A trusted push workflow publishes all original HOME PNG paths, metadata and a V2 SQLite overlay to the public asset branch and versioned release. Existing baseline stays immutable.

Expected Git-tree audit: 10,641 source paths, 7,484 baseline, 3,157 missing,
1,116 aliases to existing bytes, 2,028 new unique blobs, 13 aliases within
the delta. The new workflow must independently verify SHA256 before acceptance.

## LA (HUB-078–079)
Upstream PLA_Resources: feat/pla-astc-trinity-batch at ae620d84d6ea45efe1e7e26bdc74bf307170bdc7.
Reuse extract_pla_gfpak.py, convert_pla_bntx.py and audit_pla_bntx_final.py.
Build a versioned LA 1.1.1 package with native paths, texture/member references,
hashes, usage, and verified semantic selector evidence when available.
Inventory and extraction are not proof of species/form/item/ball/type IDs.
Use canonical game id LA; upstream repository name is PLA_Resources.
No images or package currently claimed imported.

## BDSP (HUB-080)
Reuse research/bdsp-unpack-20261126 and bdsp_core.py, bdsp_focus.py, bdsp_selector_trace.py.
Existing core package is not proof of auxiliary coverage. Audit Unity object
and Sprite/atlas rectangle evidence, item, ball, type, ribbon and wallpaper
selectors; emit explicit missing/candidate/verified states. No new package yet.

## HUB-081–087
Keep the seven-source release lock intact. Add an independent eight-source
snapshot only after HOME delta and LA/BDSP packages have real validation.
Retain exact provenance and physical/alias counts separately. Verify SQLite
integrity and foreign keys, resolver lookups, .NET parity, candidate gating,
and resource browser filtering by source, usage and mapping evidence.
Publish validated images within the owner-confirmed scope only; keep ROM and credentials excluded.
