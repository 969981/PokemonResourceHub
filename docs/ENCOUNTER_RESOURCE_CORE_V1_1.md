# EncounterResourceCore V1.1 — Native source inventory
- SV 4.0.0: [61 targets / 11 packs](../encounters/indexes/sv400-native-locations.json) are locator evidence, not extraction or byte verification. Four native CLI files are archived; full pinned pkNX dependencies still required. 223 TRCOL dependencies require separate extraction evidence.
- ZA 2.0.2: four native FlatBuffers data files and four BFBS schemas indexed with pinned Git blob and size. Full scene inventory and native PKL export remain pending. Format, crosswalk and activation-condition guides archived.
- PLA 1.1.1: nine original-file references, including GFPak, outbreak tables, poke_misc and place names. Partial inventory: common metlist text and pinned pkNX dependencies are still required. PKL read/edit and static/gift guides archived.
- Restore indexed payloads locally: `python encounters/local_materialize.py --sources /local/sources --output /local/encounter-payloads`. This is not a native generator.
- Audit the snapshot bytes and manifest: `python encounters/audit_manifest.py`. This does not test extraction, semantic parity or runtime legality.
- No original or derived game payloads copied into the public hub. Reference PKL, native generated, parsed and postprocessed stages remain distinct.
