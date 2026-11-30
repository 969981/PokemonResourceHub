# EncounterResourceCore V1.4

## LGPE native zone lookup
Pinned LGPE commit 74bcb0f16db16ecb0498d23fd28d9346cff3193e. Actual binary inspection (independent connector-side FlatBuffers uint64 and AHTB parser): 5131-byte ZoneNameHashTable.tbl, 257 entries and 257 unique hashes, exact input consumption. Both 27848-byte encounter BINs contain 70 unique ZoneID values; 70/70 each match the native table. Independent decoded JSON join agrees when uint64 values are preserved exactly. The label-hash algorithm is not asserted here (use the stored hashes); native-to-PKHeX location numbers are unknown. Do not coerce uint64 to JS Number or assume AHTB index is LocationID.
Run `python encounters/lgpe_zone_crosswalk.py --source /local/LGPE_Resources --output /local/lgpe-zones.json`. The output is local only, uses pinned blob checks and fails on duplicates/missing entries. PKHeX location explicitly null.
Upstream research: LGPE-Research/scripts/research/check_ahtb_zone_crossrefs.py and check_encounter_lookup_fields.py. Both are exact-build research, not proof of live gameplay.

## BDSP reference PKL
Pinned PKHeX a5311f9f55a84376fd2e2499b25d9fb9640d9f2d, EncounterArea8b.cs / Encounters8b.cs. Magic bs, u16 count and u32 offset table. Area: u16 location, u8 slot type, u8 reserved. Slot: u16 packed species (bits 0–9), unassigned bit10 preserved, form bits 11–15, u8 minimum and maximum level. Actual overworld reference inspection: BD 747 areas/5200 slots/26784 bytes; SP 747 areas/5199 slots/26780 bytes. Both use types 1/2/3/4/5/8, reserved zero. Do not interpret bit10 as a known condition. Underground files use the same reader in Encounters8b.
`python encounters/bdsp_pkl.py verify /local/encounter_bd.pkl`.

## Acceptance
`python encounters/verify_reference_pkl.py` fetches six public pinned PKHeX reference files in memory, verifies sizes and Git blobs, then runs actual Python byte roundtrips. No reference payload uploaded or stored. This does not verify native conversion or legality.
Synthetic tests cover uint64 join and rejection, BDSP codec and bit10 preservation. CI executes them and the public reference gate.
Next: independently establish native map/zone to legality location, crossover flags and level postprocessing. BDSP Unity actual execution and object field recovery remain pending.
