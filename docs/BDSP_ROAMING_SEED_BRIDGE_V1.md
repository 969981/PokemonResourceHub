# BDSP V13.8 — seed bridge
2026-12-04. V2 CI 47337826107 passed all eight workflows.
Prior reports pin the two UInt64 record seed caller loads at 24764140
and 24787688, passing X6 into CreateFixPokeParam. InitialSpec
randomSeed (+16) and personalRnd (+32) share registered type index
32968; the callee stores X22 into both fields. New audit checks
registered UInt64 types, traces entry-reaching definitions, and replays
seven distinct 64-bit seed values, preserving other bytes. It retains
the downstream Factory field reads and the original producer/getter
windows for the next step. No EC truncation rule, full runtime or
real game save is asserted. New CI pending.
