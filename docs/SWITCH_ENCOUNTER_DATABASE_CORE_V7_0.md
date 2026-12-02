# Switch EncounterDatabaseCore V7.0 — identity order and shiny arithmetic

## Accepted prior evidence
V6.8 run 46777324925 and V6.9 run 46777973265 succeeded. Job 143108343971: 384/384 IV/ability cases, 64/64 for each raw ability input 0,1,2,253,254,255. EC/ID region 45/45 boundary and RNG state matches. EC is generated first when random, then ID; explicit values consume no RNG. Seed zero with both random: EC 0x509946a4, ID 0xd805fcac. All 120 full shiny helper probes failed on unmapped runtime metadata reads; CI success only meant evidence generation.

## Original operand observations
Downloaded artifact 15554209854. FixInitSpec rareRnd compares 0x1ffffffff (normal correction), 0x2ffffffff (rare correction), 0x3ffffffff (natural retry). Retry count zero skips loop; positive count draws and stores PID, calls IsRareColor, exits early on true or when count exhausted. Exact helper signatures take uint32 id and rnd. IsRareColor 38459372..38459404 masks low bits and tests XOR threshold 16. Normal correction flips bit 28 (38459692) only for shiny input. Rare correction computes ID-low xor ID-high xor PID-low and inserts it into PID high half (38460056) only for nonshiny input. Forced corrections call assertion after computing the output. These are static arithmetic observations pending new dynamic gate.

## Implementation
- Explicit read-only synthetic metadata pointer cell and initialized flags, no runtime call stubs. Class header is synthetic; not an actual IL2CPP initialization proof.
- Compare 40 predicate, 40 normal correction, 40 rare correction cases. Correction branches stop before original assertion call, require true assertion argument and inspect computed PID register; unchanged branches must return.
- Compare 120 seeded EC/ID/natural PID cases, including fixed PID, zero retries, 1,2,4,255 retries and crafted synthetic IDs for early shiny matches. Compare fields, raw draws and final state, require early-stop evidence. Forced-mode caller integration remains separate.
- Bounded execution budget up to 32768 only for long retry vectors. Regression tests and strict CI gate. New derived artifact; no raw native payload committed.
- V7.0 actual CI pending. Full IL2CPP construction, full forced-mode caller completion, gender/nature and roaming-save provenance remain unresolved.
