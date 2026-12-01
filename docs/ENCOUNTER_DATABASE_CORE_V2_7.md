# EncounterDatabaseCore V2.7 — PCNY and Pokewalker reference records

Pinned PKHeX commit a5311f9f55a84376fd2e2499b25d9fb9640d9f2d. Independently read both binary files through GitHub base64 content and decoded/re-encoded every 12-byte record before implementing the Python adapter.

| Reference | Git blob | Bytes | Rows | Unique species | Levels |
| --- | --- | ---: | ---: | ---: | --- |
| encounter_pcny.pkl | 40d3c5b21a49e5c20f3bbe8b07d8c81562bfd3f4 | 600 | 50 | 36 | 5–100 |
| encounter_walker4.pkl | 3ec2bade672a1995f58d96a62c46fa911d2a5113 | 1944 | 162 | 118 | 5–35 |

Both roundtrip byte-identically in the independent inspection; no zero species or zero first move. PCNY distribution values 0–11 all observed; Pokewalker gender values 0–2 observed. Reader contracts: PKHeX.Core/Legality/Encounters/Templates/Gen3/Gifts/EncounterGift3NY.cs and Distribution3NY.cs; Gen4/EncounterStatic4Pokewalker.cs and PokewalkerCourse4.cs. Both use little-endian <HBB4H. Offset 3 differs in meaning. Pokewalker course and slot derived from index divmod 6, not encoded. PCNY has no area/slot identity, uses record_index. Form, game version, shiny policy and fixed ball are reader constants rather than encoded bytes. Retain raw record hex. No runtime legality claim.

Extended reference expected count 134293 PKL records; legacy 59298 slots; combined 193591. Expected 55 reference files. Early special 212 rows, early wild 85287 unchanged. Existing schema v6 reused; no DDL change. Placeholder count unchanged. Distinct kinds pcny_gift and pokewalker. Actual Python integration CI must pass before calling this release validated.

Run: python encounters/encounter_database.py --public-reference --extended-reference --output /local/db-v27

No original game payloads or generated databases uploaded. Next: Colosseum/XD source-code static/shadow/gift/trade templates, then native extraction chain.
