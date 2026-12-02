# Switch EncounterDatabaseCore V7.7 — PersonalData full index and native accessor probes

V7.6 run 46797751401 was queued at first inspection. V7.5 decoded original PersonalTable (560 rows), AddPersonalTable (651 rows), and TamagoWazaTable (560 rows). Real Mesprit/Cresselia records already evidenced; segmented generator acceptance remains pending.

## Changes
- Reuse strict field-definition ownership parser for classes containing exact PersonalTable field-name set; read offsets and instance size from the previously anchored metadata registration candidate (six InitialSpec anchors). Offset candidates are not runtime layout proof.
- Re-decode the pinned original PersonalTable and AddPersonalTable objects. Audit 560/651 explicit row identities, id/ordinal and species/ordinal equality counts, duplicate species and duplicate explicit species/form keys. No inferred alternate-form resolution or invented canonical IDs.
- Reuse GetPersonalData/GetDataID/GetParam named method windows; probe GetParam parameters 0..63 with two independently patterned synthetic objects per layout, capturing original read offsets, widths, sites and actual return values. Read-only pages are selected from actual ADR/ADRP references in the original function. No runtime initialization or external calls stubbed. A candidate field requires a common actual read and matching return on both completed executions; incomplete paths are rejected. This is exploratory, not an accepted runtime parameter mapping.
- Added negative tests and CI artifact. Native rows are decoded from pinned source; no raw game asset or full binary committed. Actual V7.7 result pending. No merge.
