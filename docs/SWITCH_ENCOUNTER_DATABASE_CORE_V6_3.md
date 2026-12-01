# Switch EncounterDatabaseCore V6.3 — native RNG replay

## Accepted V6.2
Run 46636593591, job 142604598092 succeeded. Three named downstream windows: Xoroshiro128Plus..ctor(seed) RVA 25003232 (416 bytes), NextUInt RVA 25006096 (48 bytes), PmlUse.get_Instance RVA 38404368 (240 bytes). No downstream decode failures. NextUInt observed ROR immediate 27 at 25006108 and LSR immediate 32 at 25006124. No direct calls or conditional branches in its bounded window. Do not infer full recurrence or output from isolated shifts alone.
FixInitSpec talentPower candidate at object offset 72: six STRH initializations of 65535 at array offsets 32,34,36,38,40,42. LDRSH and CMN #1 tests for uninitialized elements, and ten proven RNG result-origin stores (five seeded, five unseeded; sixth origin lost at join). Array length candidate at offset 24; index scaling UXTW #1 at 33897460 and 33897536. Full IV deduplication semantics remain unverified.

## V6.3
- Add isolated Unicorn ARM64 replay of identity-checked NextUInt, constructor and GetRand(max) code windows.
- Twelve explicit two-word state samples across three candidate object offsets, four constructor seed samples and twelve bounded wrapper samples. Compare only complete returns against two common rotation triples and high/low 32-bit output candidates. No candidate is promoted to universal proof.
- Restrict execution to verified windows, data to synthetic object/stack, and instruction count; reject unsupported accesses and retain failures. Constructor metadata/runtime dependencies may prevent return; no fabricated stubs.
- Pin Unicorn 2.1.4 and add independent synthetic emulator guard tests to encounter CI. Derived JSON artifact BDSP-NativePokemonGenerator-V1-rng-replay.
- Local Capstone/Unicorn absent; actual CI is the acceptance gate. No raw game payloads committed. Full seed expansion, bounds, IV deduplication, and fixed-seed full generator replay remain open.
