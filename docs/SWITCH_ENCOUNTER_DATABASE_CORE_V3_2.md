# Switch EncounterDatabaseCore V3.2 — BDSP native SQLite integration and real source CI

V3.1 specialized CI passed; it ran synthetic object tests and reference-only database build, not Python native replay. This pass adds real input replay to existing workflow: fetch only the already-public pinned ugdata (not full ROM or repository), verify exact Git blob and bytes, execute native parser in integrated database, validate all exports and remove temporary outputs. No raw payload or derived database is committed or uploaded as artifact. Local execution environment DNS could not reach raw.githubusercontent.com, so new Python real replay is pending CI.

Schema user_version 7: bdsp_ug_asset (source FK, asset name/path, PathID text, byte offset/size, type index, complete metadata JSON); bdsp_ug_row (asset FK, ordinal, raw species/version/zukanflag/zone/group/target, level bounds when encoded, all raw typed properties JSON). Optional --bdsp-source, input hash checked. Expected 17 assets, 1165 top-level rows. View bdsp_ug_region_species joins same source and raw species ID to 493 species parameters, expected 491 region rows; bdsp_ug_randmark_region joins same-source FileName to region asset, expected 20 rows; bdsp_ug_position_vector expands 1500 XYZ locators with index. No runtime permission, version enum, flag index or probability interpretation. Reference counts unchanged (193591 extended reference total), native rows must not appear in reference index. SQLite integrity/FK plus JSON/CSV export parity cover new tables. New synthetic SQL relationship test.

```sh
python encounters/encounter_database.py --public-reference --extended-reference --bdsp-source /local/BDSP_Resources --output /local/db-v32
```

Next: verify new real CI, compare region tables to BD/SP reference using explicit candidate hypotheses, restore version and progression consumers, ordinary encounter source and PKL generator. No native PKL regeneration yet.
