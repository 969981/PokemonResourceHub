# Switch EncounterDatabaseCore V6.1 — native RNG and IV selection audit

## Accepted V6.0 evidence
Encounter manifest CI 46630822502, job 142584570366, succeeded.
One structural metadata registration candidate at RVA 78560984, field offsets table 78137944, InitialSpec row 63885028, type size candidate 96 bytes. All six independent field anchors agree. Five constant definitions have offset zero; seventeen instance field offsets range from 16 to 88. No runtime registration proof.
FixInitSpec (33896384) reads talentVNum at 33897244 and compares with zero and six; random calls at 33897436 and 33897512 have bound argument six. Six bounded seeded calls at 33897616, 33897672, 33897732, 33897792, 33897852, 33897912 have argument 32. Unseeded candidates also use 32. Gender field offset 64 compared with 255 at 33898460/33898556; signed nature offset 66 tested with CMN #1 at 33898612. Nature RNG calls at 33898656 and 33898672 have bound argument 25. These are static observations, not a complete execution trace.
InitCoreData directly forwards InitialSpec offsets 32/48/40 to SetPersonalRnd/SetID/SetColorRnd and 56/60/62/66/64 to species/form/level/nature/gender setters.

## V6.1 implementation
- Exact regression gate for the unique InitialSpec candidate, 22 definitions and 17 instance offsets.
- Extract IV-region branch targets, backward edges, indexed memory accesses and immediate operands, preserving original RVAs and window hash.
- Recover six pinned named RNG primitive windows (constructor, Initialize, both GetRand overloads, both GetValue overloads). Report signatures and native call targets; do not infer algorithm identity from function names.
- Synthetic backward-edge and RNG bound regression tests.
- Derived JSON CI artifact BDSP-NativePokemonGenerator-V1-rng-evidence; no game binary or data entities committed.

## Remaining
Real V6.1 CI pending. RNG exclusivity, duplicate IV position checks, primitive recurrence, seed expansion, executed order and fixed-seed replay remain unresolved. No complete native generator claimed.
