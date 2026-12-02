# Switch EncounterDatabaseCore V8.8 — accepted PersonalData and parameter reference

## Actual acceptance
Run 46811931266, job 143224053871, completed success. Read actual log and accessor artifact 15570879212.
- Compiled pinned PKHeX RNG: 32/32 seeds and 2048/2048 mixed draws/state transitions.
- SQLite artifact 15571918086: 560 personal and 651 additional rows, 24080 + 3906 field roundtrips, 559 form candidates, integrity ok, zero FK errors, two target readbacks.
- PKHeX diff artifact 15571804311: 560/560 aligned and identical across 20 fields, 11200 comparisons, 66/66 alternate form candidates, zero unresolved.
- Native GetDataID: 192/192 synthetic live-in arithmetic samples; 559/559 actual table form queries statically match species, ordinal zero uncovered. All 560 IDs equal ordinal.
- Native GetParam: 110 jump entries, 47 targets, 109 normal-return entries classified and dynamically verified; 39 scalar + 6 bitfield + 64 constant-zero. Param 48 branches to 38408740 then GFL.ASSERT call 38408748. No assertion-path return claim. Jump-table SHA256 5d750b1c72b4355c59575b2cc8289a786cdeea7b2eea057c4b6055701bebbcab. SheetPersonal type index 11576, candidate size 96, field offset row 64397208, 43 offsets match the previously inferred layout.
- SQLite-backed native segmented generation artifact 15571714530: 32/32, source rows verified, synthetic caller inputs, native lookup/save/full generator not verified.

## Implementation
Added logical parameter reference and SQLite get_param(species,form,param), checked against accepted native dispatch and exact metadata offsets in subsequent audit. Explicitly reject 48 and out-of-range parameters. Added regression tests for all parameter categories and six EV shifts. New implementation CI pending; accepted evidence is from the preceding fixed commit.

## Remaining
V8.7 expanded CreateFixPokeParam CI 46812524311 queued at inspection. No new callee instructions claimed. Prior save artifact 15570917624 confirms OnPostBattle calls status setter with 3 at 46385032 and 2 at 46386060, and after IsMovePokemon check, GetMemberPointer at 46386392, SetMovePokeData at 46386404, JumpMovePokeAffterBattle at 46386444. Native enum meaning and capture PID adjustment still need evidence. No raw game binaries committed; no main merge.
