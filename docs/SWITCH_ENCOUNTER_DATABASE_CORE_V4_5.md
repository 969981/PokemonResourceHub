# Switch EncounterDatabaseCore V4.5 — static encounter source inventory

## V4.4 observed CI
Run 46568041244, job 142371879507, head b7a88b4: source links 6/6, area 1644/1644, slots 57922/57922, exact match test groups 57922/57922, four PB8 legality smoke samples passed. This is a real pinned PKHeX.Core consumer, not a native runtime proof or exhaustive PB8 legality validation.

## V4.5 original source inventory
Pinned BDSP_Resources revision 9f4f1fffc210919fd1ee0fa1362476ca52293e30:
- Dpr/ev_script: 552043 bytes, Git blob af018a5221a00fdad859f851043abab4e73ef968.
- Data/Managed/Metadata/global-metadata.dat: 12496504 bytes, Git blob e30619aa33912535fe82e12f09bc2fba97684be7.
- gamesettings and masterdatas: existing verified inputs.
The complete Git tree (18204 entries) has no standalone mvpoke, legendpoke, fixedpoke paths. The new scanner verifies all source fingerprints, reads IL2CPP identifier string table with offsets, and inventories Unity objects, names, TypeTree fields, and candidate tokens with serialized-node/object coordinates. A raw string match is not a decoded event opcode, method identity, or native encounter relationship. Unsupported Unity layouts are explicitly reported, not silently marked decoded. Reports are temporary local outputs; no original or derived payload is uploaded or committed.
Run with --source for local inputs or --public-pinned for existing public pinned sources. New CI must be observed before claiming the scanner ran successfully.

Next: identify exact script record schema, event opcode-to-method registration, metadata method definition and native function address, then verify static, roaming, legendary encounter parameters and provenance before generation.
