# Switch EncounterDatabaseCore V7.8 — independent PKHeX PersonalData comparison

V7.6 run 46797751401 and V7.7 run 46799101778 remained queued at inspection. No new native accessor acceptance claimed. V7.5 run 46795255959 proved the native PersonalTable contains 560 rows.

## Pinned independent PKHeX evidence
Read kwsch/PKHeX revision a5311f9f55a84376fd2e2499b25d9fb9640d9f2d:
- PersonalInfo8BDSP.cs blob 78ade0e88701d8ab93529d19072146492a32c922: 68-byte row and explicit offsets.
- PersonalTable8BDSP.cs blob b224d05d197b1395ca735e56f320fd26e4ad2c6a and PersonalInfo.cs blob 684e29a8b72eb55ba254505e80524d2539cbbfdb: FormIndex uses base species for invalid/no form; otherwise FormStatsIndex + form - 1.
- personal_bdsp blob 25e7ec955631e1378f5bebdb520f1bd0da59f14e: directly decoded 38080 bytes / 560 rows. Species 481 and 488 each match the original seven fields (sex, friendship, three abilities, form_index, form_max), 14/14. This is data parity, not RNG or native accessor parity.

## Implemented full-row difference gate
- Decode pinned PKHeX rows and original serialized PersonalTable independently; check both identities. Align unique native ID to PKHeX index only when explicit species also matches, retain unresolved rows. Compare 20 candidate semantic field associations per aligned row; report per-field counts and row differences without forcing equality for unrelated values. Gate target species seven-field agreement.
- Report PKHeX alternate-form index candidate against both tables' explicit species identifiers; no native GetDataID proof. Include negative tests for wrong species, offsets, target mismatch and reordered input.
- Run before the exploratory V7.7 accessor audit in public CI so compatibility evidence survives a later accessor failure. Only derived report, no raw binary committed. Actual full-table comparison and test execution pending; no merge.
