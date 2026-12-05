# Switch EncounterDatabaseCore V7.6 — original roaming species PersonalTable bridge

## Accepted V7.5
Run 46795255959, job 143167671046 succeeded. Pml contains two files, candidate personal_masterdatas 125957 bytes, git blob edd98fb2f0d84d2b76de0ab0fbdf7da809708871. Three fully consumed objects: PersonalTable 560 rows, AddPersonalTable 651 rows, TamagoWazaTable 560 rows. Explicit monsno 481 and 488, form_index 0, form_max 1. Mesprit sex 255, initial_friendship 140; Cresselia sex 254, initial_friendship 100; all three ability IDs 26 for both. Artifact 15563278559. This proves serialized rows, not runtime GetDataID.

## V7.6 implementation
- Validate pinned source identity and unique PersonalTable object/array and explicit monsno; keep object SHA256 and row ordinal as evidence only.
- Compose actual native prefix, gender arithmetic after lookup, and fixed-friendship tail using these two original rows. Carry actual RNG state between segments. 2 species x 8 seeds x 2 ability configurations = 32 cases. Compare prefix, gender, tail and RNG trace/state. Caller uses synthetic seed/ID and explicit assumed generation settings; not a claim of roaming save provenance or exact CreateSimpleParty default fields.
- Export native GetPersonalData (38407328), GetDataID (38407760), GetParam (38408176) method signatures, direct calls, operands and window hashes using existing metadata audit. No runtime lookup stub.
- Add regression tests, CI gate, derived JSON report. V7.6 actual CI pending. Ability ID and default friendship come from original decoded row; runtime parameter accessor mapping and form index must still be proven. No raw game payload committed, no main merge.

Next: read getter operand evidence, resolve switch table and field offsets, verify original accessor arithmetic and DataID mapping, then validate roaming save seed origin and pinned PKHeX difference.
