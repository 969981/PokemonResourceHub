# Switch EncounterDatabaseCore V7.2 — native size and gender arithmetic

## Accepted V7.1
Run 46783887968 / job 143128762885 succeeded. Nature 208/208, all fixed natures 0..24 and random sentinel -1; no state/draw differences. Four named helper windows recovered. Size exploratory probes returned 20/24; input 256 failed at 33901112 because the read-only jump table was unmapped.

## Native arithmetic observations
- GetSexAtRandomInPersonalDistribution (33900768): PersonalData parameter 20; ratio 0 returns 0, 254 returns 1, 255 returns 2 without RNG. Other uint8 ratios call GetRand(253), compare result+1 < ratio at 33900992..33901000. GetCorrectSexInPersonalData is distinct: fixed-sex cases selected using ratio byte at personal row+0x2e; mixed-sex input 2 becomes 0, other values preserved. The latter is static only.
- GetSizePersonalValue (33901056): signed 16-bit comparison against 256, lower values returned unchanged (including raw uint16 32768..65535 interpreted as negative); 256..261 use original six-byte table at 0x3d5d260, targets relative to 33901128 with four-byte scale. Branch bodies implement (129,128) sum, 16, 32+16, 160+48, 32+208, 16+240. Input >=262 within positive signed range hits assertion; no assertion behavior assumed.
- GetTokuseiNo (38461936) asserts index <3, maps index to PersonalTable parameter 26+index, resolves species/form DataID then obtains parameter. Static mapping only, actual species data not yet dynamically verified.

## V7.2 gate
- Read exact six-byte native table and verify target set against all six branch entries, map read-only in emulator. Compare 96 size vectors (eight seeds, twelve inputs), output, ordered RNG bounds and final state.
- Start gender arithmetic after PersonalData GetParam at 33900892; supply raw ratio and seeded wrapper explicitly, stop before original epilogues. Four seeds x all 256 ratios = 1024 comparisons. No lookup or external runtime stubs.
- Unit tests and strict differential gate; new derived JSON artifact. Actual V7.2 CI pending. Size mapping by input not asserted until native table read succeeds. Full generator, fixed-sex correction dynamic replay, PersonalData lookup, unseeded path, and species ability mapping remain open. No raw game payload committed.
