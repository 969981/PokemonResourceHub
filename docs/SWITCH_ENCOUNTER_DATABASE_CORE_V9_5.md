# Switch EncounterDatabaseCore V9.5 — fixed roaming species and nature matrix

V9.4 run 46832793452 job 143293771915 was still in progress at inspection; new capture reverse-chain and version/event wrapper results are not claimed.

## Implemented
- Extend bdsp_native_roaming_personal_replay.py with optional --fixed-roaming, retaining existing 32-vector synthetic test unchanged.
- New matrix: Mesprit and Cresselia, eight UInt32 seeds (0,1,2,3,4,5,0x12345678,0xffffffff), 25 fixed natures and one random-nature sentinel, 416 cases. Fixed EC, random ID, one random PID, 3 guaranteed IVs, ordinary ability, level 50. Real PersonalTable rows cross-checked through the read-only SQLite interface.
- Compare original prefix, gender path, tail and RNG state to composed reference. Require 416 distinct species/seed/nature tuples, EC==seed, two identity raw draws, and exact nature/size bounded draw sequence: [25,129,128,129,128] for random nature, [129,128,129,128] for fixed nature.
- Add a separate CI artifact. No complete IL2CPP allocation, capture ID/PID or full PB8 serialization proof claimed. This verifies a composed segmented model and does not exercise the lead ability activation branch.

Next: read V9.4 capture upstream evidence and classifier wrapper status; repair any failing original replay anchors before extending capture-output validation. No raw binary committed, no main merge.
