# Switch EncounterDatabaseCore V4.3 — Hub schema8 BDSP integration

V4.2 strict CI passed run 46565690257: 4 files, 1644 areas, 57922 slots, all target Git blob and SHA256, local generated SQLite roundtrip verified, native zui vector association passed. Generation reads no reference payload; policy remains calibrated, not runtime-proven.

Schema8 adds native objects and sheet rows, native field slots, generated area ordinals, source input links. Optional --bdsp-full requires --bdsp-source with all three pinned original containers. Fresh regeneration runs strict four-file gate inside the Hub builder, then inserts generated slots into pkl_record with native_generated source layer and proof, and preserves empty areas in bdsp_generated_area. Replays each binary from Hub tables. Expected 83 extra native objects (5 gamesettings, 77 masterdatas, 1 minimap), 19032 native MonsLv slots, 1644 generated areas, 57922 generated slots, six source links. Existing 17 underground assets and 1165 native rows retained. Reference index remains 193591 extended; generated rows never included. Existing optional UG-only path preserved. All new data tables participate in JSON/CSV parity and FK checks. New full integration real CI pending; no PKHeX runtime legality verified. No data payload committed.

```sh
python encounters/encounter_database.py --public-reference --extended-reference --bdsp-source /local/BDSP_Resources --bdsp-full --output /local/EncounterDB-V8
```
