# EncounterDatabaseCore V2.1 — ZA and SWSH adapters

V2.0 real reference CI passed 59,298 slots and 1,714 areas. Schema user_version 2 introduces catalog_record and derived_catalog source layer. ZA native config and crosswalk remain separate records linked by native_record_id, not flattened into legality slots. SWSH original-derived CSVs are not newly decoded ROM resources.

Actual independent connector-side read of pinned ZA encount_data_array.bin (503348 bytes; 13 DB groups with counts 144,119,3,222,82,15,234,214,198,18,8,238,471) yielded 1966 records. Pinned za_encounters.csv has 1966 unique db/row keys, 1966 IDs; comparison of ID/dev/form/levels/gender/rare/nature matched 1966/1966. 58 dev vs national values differ. Derived categories: configured_spawn 1061, no_spawner_ref 580, spawner_without_scene_or_dimension 281, official_static 44. These are static configuration classifications, not runtime proof. SWSH actual pinned CSV inspection: gift 31, static 647, trade 23, all unique record indices; 701 records total. Existing original-derived catalog, no new original binary decoding in this pass. No payloads published.

New fields: source_group/source_index 原版分组与行; kind 配置类型; native_id 原版配置ID或哈希; native_dev_no 原版开发编号; native_species 原版或衍生物种; native_form 形态; national_species_candidate 全国图鉴候选编号; level_min/max 等级; category 研究分类; native_record_id 原版记录外键; evidence_status 证据状态; properties_json 保留字段。Raw CSV values remain strings; 64-bit event hash is text.

Run:
```sh
python encounters/encounter_database.py --pkhex /local/PKHeX --lgpe-source /local/LGPE_Resources --za-source /local/ZA_Resources --swsh-source /local/SWSH_Resources --output /local/encounter-db-v21
```
Optional sources must match manifest Git blobs. ZA adapter decodes native encounter table and checks derived CSV coverage, then creates 3932 catalog records (1966 native +1966 derived). SWSH adds 701 derived rows. Combined expected catalog 4633, not unique encounter count. JSON/CSV parity extends to catalog_record. Actual complete local Python import of original inputs remains pending; connector-side independent counts above and synthetic test coverage are separate. CI still runs actual public PKHeX reference mode only. SV needs 61+223 extraction provenance and five generated PKLs; PLA needs native export evidence and actual GFPak pipeline. Neither adapter is implemented yet. Next: integrate these with explicit generated/reference source layers, ZA spawner links and SWSH wild original catalog.
