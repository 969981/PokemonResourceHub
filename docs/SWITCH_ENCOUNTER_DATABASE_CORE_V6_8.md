# Switch EncounterDatabaseCore V6.8 — accepted IV and ability-index continuation

## Accepted V6.7
Run 46694823027, job 142811802765 succeeded: 192/192 IV vectors, 64 with duplicate position draws, 32/32 for each count 0..5. Verified final IV array, bound sequence, count of successful selections and two-word RNG state. V6.6 run 46694227828 passed only 51/96 because it missed the alternate IV exit; the corrected V6.7 gate supersedes it. No full constructor or Pokemon generation assertion.

## Native ability index observations
FixInitSpec compares offset 68 (tokuseiIndex) to 254 at 33897936 and 33898256. The 254 path uses bound 3 at 33897952. The 255 path is checked at 33898264 and uses bound 2 at 33898280. Seeded paths converge at 33898288 (RandomGenerator.GetRand), then store the result at 33898352. Other values skip randomization. These are instruction-level index semantics, not species-specific ability availability.

## Implementation and acceptance gate
- Refactor accepted IV reference into generate_iv(rng,count,initial_iv) to preserve the existing RNG state between attribute stages.
- New combined IV + ability replay starts at 33897244 and stops at 33898356, before form/gender/nature handling. No external runtime stubs. Eight seeds, four guarantee counts, six index inputs (0,1,2,253,254,255), two initial arrays = 384 native vectors. Compare IV, ability index, successful selections, complete bound sequence, final RNG state. Index 253 is only a raw preservation control, not a legal ability slot.
- Added pure unit tests for sentinel RNG consumption, raw preservation and shared RNG state.
- Export complete FixInitSpec operand evidence (derived report only) for subsequent EC/PID, shiny, gender and nature analysis; no raw binary payload committed.
- Real V6.8 CI pending. Species-specific ability mapping, unseeded generation, >=6 guarantee assertion, full generator still unresolved.
