# EncounterDatabaseCore V2.5 — ZA reference codec and reference query index

V2.4 CI actually passed 52 tests, 105723 reference records and all SQLite/JSON/CSV checks. V2.5 adds two fixed PKHeX reference files at a5311f9f55a84376fd2e2499b25d9fb9640d9f2d. Independent connector inspection: normal 9568 bytes, 99 areas, 1121 slots, alpha366, shiny random1110/never10/always1, 192 species,206 species-form pairs; hyperspace 9996 bytes, location273, 1248 slots, alpha624, all random, 328 species,368 species-form pairs. Both use BinLinker16 and 8-byte slots, gender bytes 0/1/255. All inspected slot bounds and area headers valid. Reference codec byte replay required in CI.

Independent comparison to pinned ZA derived crosswalk CSV: 460 distinct national-candidate/form pairs, 379 reference union pairs, 195 common between both reference files, 11 normal-only, 173 hyperspace-only. All 379 reference pairs appear in derived CSV, 81 derived-only. This is species/form presence, not location, condition, availability or legality verification. No inference that 81 are missing PKHeX records. If --za-source and --extended-reference are both supplied, output za_reference_coverage.json with full unmatched pairs; requires complete pinned original import.

Schema user_version 5 adds reference_encounter_index, a unified national-ID view over legacy slot and pkl_record tables restricted to source.layer='reference'. record_table + record_id identifies original row; source_id links revision and hash. Does not expand location lists or deduplicate encounters, does not include native or generated records. Expected new 2369 rows; 48794 extended rows +59298 legacy slots =108092 total. CI requires view count parity. No native ZA PKL regeneration in this pass. No payloads uploaded.

Run: python encounters/encounter_database.py --public-reference --extended-reference --output /local/db-v25

Example SQL:
```sql
SELECT game,edition,kind,COUNT(*) AS records
FROM reference_encounter_index
WHERE species_national=25
GROUP BY game,edition,kind;
```

Next: earlier generation codecs and pinned reference inventory, BDSP native Unity replay and remaining original source generation.
