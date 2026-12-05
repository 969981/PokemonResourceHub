# Switch EncounterDatabaseCore V3.9 — Native BDSP field encounter SQLite and comparisons

V3.8 seven checks passed; run 46558742245 job 142340400202 reports full decode of all five objects. FieldEncountTable_d PathID 361824127573837173 offset 7164112, FieldEncountTable_p PathID -9035030829162387677 offset 255688, each 140180 bytes. MapInfo 470164 bytes (658 ZoneData/658 Camera), GameSettings 140 bytes, MapAttributeTable 6512 bytes (256 Data rows). Per edition 183 table, 16 urayama, 6 mistu, 4 honeytree, 64 safari, 29 mvpoke, 37 legendpoke, 18 zui. MonsLv three int32 fields in native order maxlv/minlv/monsNo. First region array sizes 12 ground, 2 each tairyo/day/night, 4 swayGrass, 2 each of five GBA vectors, 5 each water/three rods. Preserve all raw fields, including zero/sentinel entries and inactive candidates. No claim that GBA or any other field is runtime-enabled. GameSettings local PPtr values cross-check in new CI.

Independent read of pinned BD/SP ordinary PKLs: both 747 areas, 160 distinct locations, 6 slot types (1,2,3,4,5,8), respectively 5200/5199 slots. Type 1 areas165 slots4253/4252; type2 areas140 slots203; type3 areas140 slots159; type4 areas140 slots206; type5 areas141 slots211; type8 areas21 slots168. Type1 includes nonbase Unown/Shellos/Gastrodon forms. Reserved bytes zero. Native vs PKL row comparisons pending new CI.

New standalone native SQLite sidecar retains full source objects, ordered region records, raw MonsLv slots, all seven auxiliary sheets, MapInfo ZoneData. This is separate from Hub schema7; no reference rows are inserted. New audit compares positive native species/level triples with pinned PKL using stable dedup, ignores forms explicitly, tests five ground policy unions and four aquatic candidates, retains duplicate zone candidates and all equal minima. Empty areas and missing zones counted. Type8 not assigned a native source yet. Does not generate PKL or establish legality. Raw source and derived DB/report stay local, not committed. New Python replay pending CI.

```sh
python encounters/bdsp_gamesettings_native.py --source /local/BDSP_Resources --output /local/native.json
python encounters/bdsp_field_database.py --input /local/native.json --db /local/field.sqlite --output /local/field-audit.json
```
Next: inspect actual field-length/positive counts, reference mismatches, shape-specific rules, special honey/Unown/safari data and independent PKL conversion.
