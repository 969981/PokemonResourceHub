# Switch EncounterDatabaseCore V3.8 — Native ordinary-wild source located

V3.7 real input CI passed: https://github.com/969981/PokemonResourceHub/actions/runs/46557825811, job 142337237172. Actual gamesettings scan: CAB-622a63349ae1e87f40fc5a6ca513dba4, 3881 objects, 15 types, 8 matching candidates: FieldEncountTable_d, FieldEncountTable_p, GameSettings (assets/scriptableobjects/gamesettings.asset), MapInfo, MapAttributeTable, WaterSettings, Sinnoh, Safari. FieldEncountTable names include zoneID, honeytree, safari, nextZoneID; GameSettings fieldEncountTable_d/p; MapInfo ZoneData/ZoneID. Ordinary wild source localized, actual species row decoding not yet proven. Masterdatas real replay: 21 HoneyTreeIndex, 4 HoneyTreeShake, 169 UgJumpPos, 75 MapWarp objects.

New strict TypeTree compiler/decoder handles nested structs, vectors/arrays, primitives, strings, alignment and pointer child fields; rejects unknown leaves, duplicate struct fields and trailing bytes. Decodes five target objects, logs exact TypeTree and aggregate shape, local JSON includes decoded data, no payload upload. Unsupported auxiliary objects individually reported; both FieldEncountTable objects must consume entire byte span for CI success. Real decoder pending new CI; no inferred field layout or PKL generation yet. Known source blob pinned by existing masterdata source verifier.

```sh
python encounters/bdsp_gamesettings_native.py --source /local/BDSP_Resources --output /local/gamesettings-native.json
```

Next inspect actual field schema and array counts, then typed grass/water/fishing/safari/honeytree tables, native/reference slot correlation, zone map, independent PKL conversion.
