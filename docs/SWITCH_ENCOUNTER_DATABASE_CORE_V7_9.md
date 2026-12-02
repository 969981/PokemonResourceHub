# Switch EncounterDatabaseCore V7.9 — pinned PKHeX roaming RNG comparison

## Source evidence
Read exact PKHeX revision a5311f9f55a84376fd2e2499b25d9fb9640d9f2d:
- Roaming8bRNG.cs (Gen8b/Methods path: PKHeX.Core/Legality/RNG/Methods/Gen8b/Roaming8bRNG.cs), blob 0c01221c6563ad3a52ce36a9a00997885875e770.
- EncounterStatic8b.cs (PKHeX.Core/Legality/Encounters/Templates/Gen8b/EncounterStatic8b.cs), blob 0963c61132c2f2476ee9dc39b6aa0652f86f1314.
- Xoroshiro128Plus8b.cs (PKHeX.Core/Legality/RNG/Algorithms/Xoroshiro128Plus8b.cs), blob 27c10331408ef5f6fd019c0e32bf5cd0148a04b5.

SplitMix64, rotations 24/37, shift 16, high 32-bit output and bounded modulo agree statically with the native arithmetic already verified in earlier rounds. PKHeX does not explicitly include the native both-zero state guard.
Roaming-specific PKHeX code uses the EC as its uint32 seed, draws fakeTID then PID, preserves shiny category when revising PID for actual trainer ID, generates distinct guaranteed IV positions and remaining IVs, draws ordinary ability index, and consumes size draws. Its validation supports ordinary, Cute Charm and Synchronize end paths. These are PKHeX source observations, not original game roaming caller proof. The native general generator alone does not establish EC-as-seed or fakeTID provenance.

## Independent compiled differential
Compile the actual pinned PKHeX Xoroshiro128Plus8b source, using existing CI's pinned checkout and .NET SDK. Verify source blob, export 32 seed initial states and 64 mixed raw/bounded draws per seed, exact hex states. Compare all 2048 outputs and state transitions with native-evidenced Python reference. Fail on mismatches or malformed vector counts. No copied upstream implementation or binary committed.
V7.6–V7.8 jobs still queued at inspection. Actual V7.9 acceptance pending. Remaining: native roaming save/seed origin, fakeTID/PID caller provenance, GetDataID/GetParam execution, and end-to-end game-specific correlation. No merge.
