# Switch EncounterDatabaseCore V6.5 — native seeded RNG

## Accepted V6.4 evidence
Runs 46637757236 and 46638366752 passed. Job 142610737707: unique NextUInt model uses object state offsets 32 and 40, rotation/shift triple (24,16,37), high 32 bits of the uint64 sum. All four 64-step chains match (256/256). Wrapper reference at offset 16 and UDIV/MSUB remainder mapping matched 24/24 positive bound samples. Other 48 pointer-offset samples fail unmapped reads. All four full constructor attempts fail at 25003252 due to missing IL2CPP data.
Constructor arithmetic begins at 25003480 after base construction, uses seed in x20 and object in x19, mixes seed+0x9e3779b97f4a7c15 and seed+0x3c6ef372fe94f82a using shifts 30,27,31 and multipliers 0xbf58476d1ce4e5b9, 0x94d049bb133111eb. Both-zero guard sets s0 to 1. STP stores states at object+32 at 25003604. These are static operand observations, not full constructor replay.
## New implementation
- NativeSeededRng Python reference with SplitMix64 seed expansion, verified NextUInt recurrence and positive bound modulo.
- Isolated original arithmetic block replay from 25003480 to 25003608, with explicit x19/x20 live-ins. No allocator stubs or native binary patching.
- Strict CI gate: 64 seed-state comparisons and four 64-step mixed-bound sequences (256). New artifact preserves exact hex state values.
- Unit tests for known seed vector, uint64 seed / positive uint32 bound validation, and sequence consistency.
- Full IL2CPP construction, IV selection semantics, Pokemon generation and PKHeX cross-reference remain open. New real CI not yet accepted. No raw game payload committed.
