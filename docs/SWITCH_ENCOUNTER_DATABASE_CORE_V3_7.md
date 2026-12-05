# Switch EncounterDatabaseCore V3.7 — masterdata and gamesettings inventory

V3.6 real-source fixed-policy hash generation passed, Actions 46556907277. Independent connector-side masterdatas inspection at pinned BDSP 1.3.0 source: 449274 bytes, 36 types, 1176 objects. HoneyTree PathID 2015272996563487159, offset 1704432, size 452; HoneyTreeIndex array count 21, fields ZoneID/HoneyStartFlag/HoneyPosXZ; HoneyTreeShake fields Big/Normal/None/Super (shake settings, not species tables). UgJumpPos PathID -3680963176855096104, offset 389464, size 3428; count 169, fields ID/MapGroupID/ZoneID/Locators. 75 MapWarp_UGSPACE objects (68 regular/7 large), TypeTree Position/GruopID/Size/WarpZone/WarpIndex/InputDir/FlagIndex/ScriptLabel/ExitLabel/ConnectionName. Original typo GruopID preserved. FieldEncount belongs to TrainerTable; no ordinary wild species table demonstrated in masterdatas. New Python strict typed readers, exact byte consumption, target counts, source hash and object paths.

gamesettings: Dpr/scriptableobjects/gamesettings, size 18056668, blob cc7d7cb9ba6c166303915ac0d809d2ab16df2821. Connector fetch returned empty content due to large-file boundary; no actual contents inspected. New independent CI step downloads pinned public source into memory and inventories serialized objects, local pointers, TypeTree names and candidates; unsupported layout fails explicitly. It does not claim ordinary wild decoded. Report local only, no original or converted payload uploaded. Existing 64 MiB UnityFS expanded-size bound deliberately retained; if actual input exceeds it, inspect header before extending. New Python real replay pending CI.

```sh
python encounters/bdsp_masterdata_inventory.py masterdatas --source /local/BDSP_Resources --output /local/masterdatas.json
python encounters/bdsp_masterdata_inventory.py gamesettings --source /local/BDSP_Resources --output /local/gamesettings.json
```
Next: read gamesettings CI candidate inventory and locate actual wild species data; use original map settings to remove calibrated policy assumptions. HoneyTree encounter species/probabilities still unlocated.
