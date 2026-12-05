# EncounterDatabaseCore V2.4 — Sword/Shield nine reference tables and Max Lair rebuild

V2.3 CI: 48 tests, 59298 legacy reference slots +35670 extended reference rows; SQLite/JSON/CSV parity passed. V2.4 expands extended reference mode by nine pinned PKHeX files (0660d1e1f4924b8478daec73281bb8071a82ad19): Sword hidden 62 areas/424 groups/863 slots, Sword symbol 123/584/1050, Shield hidden 62/423/855, Shield symbol 123/586/1057; nest 2156+2151, dist 1171+1179, Max Lair 273. New reference rows 10755, expected total reference rows 105723. Wild raw weather mask, slot type, group and slot ordinals retained. Nest levels are inferred rank bounds, not encoded level fields. Fixed format original fields and derived annotations retained; event activation unknown. All nine require byte-exact codec roundtrip during CI.

Actual independent connector-side native Max Lair replay: pinned SWSH original underground_exploration_poke.bin 23296 bytes, blob f1ff8a184aec3bf65a4892ebb4bfe37cbd0c9bb5. 273 native rows, level65 226 and level70 47. Read original fields 3/4/7/8/19/21–24, convert ability 0/1/2 to 1/2/4, GMax 1/2 to 0/1; stable species sort and encode 14-byte records. Result 3822 bytes, exact equality against pinned PKHeX reference bytes. New local adapter reuses archived rebuild script and verifies original and reference blobs against manifest, then records native_generated provenance separately. This is not evidence of runtime availability or shiny RNG. Nest/dist remain reference only. Original wild CSV remains pending.

```sh
python encounters/encounter_database.py --public-reference --extended-reference --output /local/db-v24
python encounters/encounter_database.py --public-reference --extended-reference --swsh-source /local/SWSH_Resources --output /local/db-swsh-v24
```

The second command requires pinned source checkout, includes previous 701 derived catalog rows plus actual local Max Lair rebuild. Actual connector replay described above is independent of pending Python local import. No original payloads committed.
