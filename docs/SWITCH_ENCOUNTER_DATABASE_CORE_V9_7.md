# Switch EncounterDatabaseCore V9.7 — RoamingEncounterCore V1 reference interface

## Accepted evidence
Run 46834137399 job 143298240529 completed success. Artifact 15581198111 read back locally: 416/416 native segmented vectors, source rows and SQLite readback verified, exact EC and two identity RNG draws and tail draw sequence. Native runtime lookup, roaming save and full generator flags remain false.
Example actual vector species 481 seed 0 fixed nature 0: temporary ID 1352222372, PID 3624271020, internal IV order [31,3,0,31,29,31], gender 2, friendship 140, height 188 weight 84. Random nature gives 24, height 118 weight 82 with identical prefix.

## New API
bdsp_roaming_core_v1.py: RoamingInput, reconstruct, capture_reference, verify_native_matrix. Only species 481/488, form 0, level 50, uint32 Seed, nature -1 or 0..24. Uses pinned canonical traits; if caller supplies original SQLite traits, mismatch rejected. Capture_reference composes ordinary PID preservation, flags PKHeX excluded seed 0x7fffffff, and does not claim PB8 legality or native runtime capture proof. Not a save file writer.
Tests use actual seed-zero vector, strict input scope, capture category preservation. CI compares all 416 fresh original vectors including intermediate RNG states. New API gate pending. V9.6 46834997419 still in progress at inspection; no new coroutine ownership claim. No main merge, no raw binary committed.
