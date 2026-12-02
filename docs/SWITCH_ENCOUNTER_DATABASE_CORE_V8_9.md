# Switch EncounterDatabaseCore V8.9 — fixed roaming InitialSpec and RNG prefix

## Accepted original evidence
V8.7 run 46812524311 job 143226050986 success. Read artifact 15570924901, native fixed parameter chain. EncountTools.CreateFixPokeParam RVA 46389568, 336-byte window SHA256 c443e6a6e06156531e5d07091ceff6511b4de805e57cb8b3c4e2968e63973f23. Static metadata method index 38661, token 100675761, arguments monsNo, level, hp, sex, seikaku, sick, random, talentVNum. Caller anchors verified both normal and Sweet Scent. W7=3 is talentVNum.

46389608 mov x22,x6. InitialSpec ctor call 46389712 ->33890768. Direct stores: 46389716 species +56; 46389728 clamped level +62; 46389732 sex +64; 46389736 nature +66; 46389740 random -> personalRnd +32; 46389744 random -> randomSeed +16; 46389752 enable flag 1 -> +24; 46389756 talentVNum -> +84. PokemonParam ctor 46389780 ->33902912. Level uses low 16 bits and clamps 1..100; HP becomes 1 if zero, otherwise min(requested,GetMaxHp), then SetHp 46389844 and SetSick 46389860.

InitialSpec ctor scalar defaults: 33890840 ID = UINT64_MAX; 33890844 personalRnd = UINT64_MAX, rareRnd = 0x3ffffffff; 33890876 form0, level1, sex255, nature65535; 33890884 ability255, rareTryCount1; 33890900 weight/height256; friendship65535 at 33890912; talentVNum0 at 33890916. The fixed function overwrites EC and seed with same random input, not ID or PID. FixInitSpec uses seed enable and passes randomSeed to Initialize at 33896644..33896656. The verified general prefix supports fixed EC and random ID/PID. Hence original reconstruction is statically consistent with EC-as-seed and first two RNG draws being temporary trainer ID and PID. Capture-time transformation to actual trainer ID not yet proven.

## Implemented
bdsp_native_fixed_roaming_replay.py runs scalar constructor defaults, actual level clamp, native assignment block and existing native FixInitSpec prefix in isolated synthetic live-ins. Composes previously accepted seed expansion and IV array initialization rather than claiming full runtime construction. 96 vectors (2 species x 8 uint32 seeds x 6 levels), compare EC, ID, PID, IVs, ability, bounds and state, require exactly two raw draws with fixed EC. Original code hashes and signature checked. CI artifact separate; new test pending.

No original binary committed, no main merge. V8.8 logical GetParam API is still being validated. Next: follow original trainer ID rewrite and shiny preservation after PokemonParam reconstruction; compare original calls to PKHeX roaming PID adjustment.
