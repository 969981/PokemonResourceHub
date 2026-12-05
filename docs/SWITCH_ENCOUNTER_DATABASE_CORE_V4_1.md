# Switch EncounterDatabaseCore V4.1 — fixed field candidate generator

V4.0 seven checks passed, real job 142356729309 (run 46563536904). Both editions: base ground stable dedup ordered match 158/158 with unique full-coverage policy ground_mons+tairyo+day+night+swayGrass among 65 ordered subsets. Aquatic exact full tuple 560/561 groups, 778/779 slots; only separate zone215 type5 Feebas slot. Safari all six groups exact, native stable unique 20 species and max base ground level. Garden exact native 16 species, highest then lowest base level (18,16). Honey 21/21 zones from HoneyTreeIndex and 21/21 groups with column-major Normal/Rare/SuperRare stable dedup, level5–15 calibrated. V4.0 zui direct ZoneID join yielded zero, not a verified form mapping.

Independent reference byte inspection: sorted location order, 747 areas/160 locations each edition; standard 140 locations x types1–5, 18 Unown locations ground only, two honey-only, extra groups appended after base groups (safari/garden type1, Feebas type5, honey type8). Unown reference slot-first then form order; 18 locations, 2736 slots, 28 forms overall. East-form reference slots at 385/407/411/489 (species 422/423). Pinned BD blob 25f2c8cf7bc3ab93bce8612bfa6176ff36cb76e9, SP 66cb1fc24f8eacc57e4937986e8e155a52085989.

New candidate generator uses decoded native table and HoneyTreeIndex only for generation, with explicit reference-calibrated Unown location/form constants, east forms, Feebas, honey levels, and base zone eligibility hypotheses. It logs duplicate zone conflicts, native zui vector values and candidate masks (no guessed direct join). Optional reference audit occurs after generation, logs mismatched area ordinals and first differing slots. Candidate generation not a release gate; CI must distinguish actual target hash identity from mere successful execution. No byte identity claimed in this round. No payload published. New tests and real input CI pending.

```sh
python encounters/bdsp_field_fixed_policy.py --input /local/native.json --master /local/masterdatas.json --output /local/field-fixed.json --audit-reference
```
Next: read candidate hash/differences, resolve native sentinel/duplicate rows and zui ID semantics, then enforce both target blob hashes on success.
