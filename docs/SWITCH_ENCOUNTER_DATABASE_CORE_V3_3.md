# Switch EncounterDatabaseCore V3.3 — BDSP edition and progression correlation

V3.2 real source and integrated database replay step passed (Actions run 46551857075). Independent connector-side actual source replay and pinned PKHeX reference read at a5311f9f55a84376fd2e2499b25d9fb9640d9f2d:

- BD reference 75 locations, 23379 slots, 182 species; SP 75 locations, 24144 slots, 183 species. Both location range 543..617 inclusive, slot type 1, 32 nonbase-form slots each. Both level-range sets match the nine native level ranges exactly.
- All six permutations of version values (one shared, one BD-only, one SP-only) compared against edition-level species unions from region and special tables. Differences sorted 4,86,184,185,225,226. Unique best shared=1, BD=2, SP=3. Native candidate counts 184/185; no reference-only species; both native-only species 50/51 (UgEncount_20). Not a runtime interpretation or permission proof. Diglett energy mechanic remains a hypothesis.
- Join each of 491 region rows to UgPokemonData by monsno; compare zukanflag to 1-based first positive flagrate. Stage rows/matches: 60/60,29/29,25/25,24/24,10/10,343/341. 489/491 matches, two stage-6 rows have no positive weight. Exact exception identities reported by new CI audit. Six-stage event mapping, rates, boosts and capture policy still unverified.
- 20 RandMark entries refer to 12 tables; no room-to-location semantic mapping proven.

New audit reads the integrated SQLite read-only, emits all six hypotheses, exact differences and progression exceptions, both reference summaries, and native level/zone set comparisons. CI checks pinned counts and observed findings; native-zone vs reference-location equality is reported, not asserted. No derived encounter payload uploaded. Existing schema 7 unchanged.

```sh
python encounters/bdsp_progression_audit.py --db /local/db-v32/encounters.sqlite --output /local/bdsp-progression-audit.json
```

Next: room mapping, special spawn and form rules, progression thresholds, native PKL regeneration. New Python audit pending CI; prior successful real native replay is distinct from this new audit.
