# Switch EncounterDatabaseCore V5.7 — BDSP RoamingEncounterCore V1 evidence

## Accepted V5.6 baseline
Run [46602904522](https://github.com/969981/PokemonResourceHub/actions/runs/46602904522), job 142488345752, completed successfully. Native candidate flow at CreateSimpleParty RVA 46377280:

| Caller | Call RVA | x0 species candidates | x1 level | x5 sex raw | x6 nature raw |
|---|---:|---|---:|---:|---:|
| EvCmdAddMovePoke | 46654380 | 481,488 | 50 | 255 | 65535 |
| FukkatuMvPoke | 32545780 | 481,488 | 50 | 255 | 65535 |

The immediate 60 in FukkatuMvPoke is not proven to be an argument to CreateSimpleParty. Native bounded analysis is not path-correlated; no complete function or branch feasibility claim. Previous stack candidate maps were empty.

## V5.7 implementation
- Model SP-relative paired stores (STP/STNP) and narrow stores with overlap invalidation, without converting absent bytes to zero.
- Map candidate SP offsets 0,8,16,24 to seikaku1, form0, form1, talentVNum for the observed static signature; actual argument types/widths and sentinel semantics still require proof.
- Verify exact pinned PKHeX Encounters8b.cs Git blob 2b9ed426ff66cfb696d79514bef1b62b5324d824 at a5311f9f55a84376fd2e2499b25d9fb9640d9f2d. Reference contains two roaming records (481/488, level 50, location 197, 3 flawless IVs).
- Require both species candidates and singleton level 50 at both observed callsites; emit four candidate/reference comparisons. Do not label location, IV count, nature or gender native-verified based on reference defaults.
- Add synthetic ARM64 paired-store test and negative comparison test. Execute Capstone test after dependency installation; publish only derived JSON evidence (no original game payload).
- V5.7 real CI pending. This is an evidence core, not a complete native generator.

## Remaining gates
BDSP-155C: recover RandomValue interval and FCMP branch direction. BDSP-157: native save layout. BDSP-178/180: verify actual stack arguments, sentinel normalization and generation callee. BDSP-181: recover index/species conditional association. SW-002 remains pending.
