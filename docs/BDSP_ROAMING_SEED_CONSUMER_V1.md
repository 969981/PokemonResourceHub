# BDSP V14.0 — seed consumer fragment composition
2026-12-04

V13.9 CI 47344963203 was still running when this change was prepared.
No new producer acceptance is claimed. Previously accepted native
identity replay has 45 boundary samples: explicit fixed values persist,
while UInt64 all-ones requests a random value. The accepted constructor
tail independently reproduces the seeded state.

The new consumer audit composes the unmodified original constructor
arithmetic with the original identity fragment. Both fields receive
the same explicit input as observed in CreateFixPokeParam. Nine UInt32
seeds (including 0xffffffff) and seven diagnostic high-word values,
each with fixed and random trainer identity, give 32 cases and 64
local executions. Canonical and all-ones sentinel results must match
the reference, other high-word outputs are diagnostic. Verify native
RNG state, draw count, identity outputs and untouched unrelated bytes.
The actual accessor storage and all seed writers remain open.
No real save access or modification. CI pending.
