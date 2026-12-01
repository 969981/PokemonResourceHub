# Switch EncounterDatabaseCore V6.6 — seeded IV subregion replay

## Accepted V6.5
Runs 46640358426 and 46640407510 passed. Job 142617754138 reported 64/64 original constructor arithmetic seed states and 256/256 seeded mixed-bound calls. All seven workflows at the V6.5 documentation commit passed. Native RNG arithmetic reference is accepted for these tested vectors; complete IL2CPP construction is not.
## V6.6 implementation
- Add explicit callee-saved live-ins and selected call-entry register traces to existing guarded emulator.
- Replay FixInitSpec IV region 33897244..33897932, verified against the original full window hash. Recover spec and RNG receiver registers from pinned operand anchors, record the seed branch candidate, use synthetic InitialSpec, array and already initialized RNG state. No external runtime call stubs.
- Candidate IV algorithm initializes six sentinels, selects distinct positions with GetRand(6), sets 31, then fills remaining slots with GetRand(32). Compare final IV array, complete bound sequence and final two-word RNG state with original execution across 16 seeds and counts 0..5 (96 samples). Require at least one matching duplicate-draw case.
- Unit tests verify candidate draw accounting for 32 seeds and all six supported counts, reject unsupported counts. Count 6 native special branch, pre-existing IV inputs, nonseeded branch, EC/PID and full Pokemon generator not asserted.
- Static live-in discovery may fail closed if original operand shapes differ or additional live-ins are required. Until real CI passes, candidate semantics remain unverified. No raw native payload committed.
