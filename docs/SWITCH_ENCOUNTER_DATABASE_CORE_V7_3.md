# Switch EncounterDatabaseCore V7.3 — continuous native generation prefix

V7.2 run 46792079027 was still running at initial inspection; size and gender acceptance must follow its actual result.

## Composed reference
- `generate_prefix(rng,...)` uses one shared seeded RNG across EC, ID, natural/fixed PID, level cap, IV and ability index; explicit unsupported inputs fail before consuming RNG.
- Forced PID modes excluded because their complete caller path and assertion return are not accepted. Species-dependent form, gender, friendship, height, weight and actual ability mapping are not included.
- 216 continuous native vectors: six seeds, four identity configurations, three IV guarantee counts, three ability values. Synthetic IDs include early shiny hits; level 101 exercises cap 100; count zero has prefilled IVs.
- Execute original FixInitSpec from 33896660 to 33898356 in one call, preserving RNG and synthetic initialized metadata. Compare every supported field, raw call count, ordered bounded calls and final two-word state. Require duplicate draw coverage.
- Unit tests check state accounting, unsupported mode rejection and validation before RNG consumption.
- New strict CI gate and derived JSON report, before size/gender gate so prefix evidence survives independent size/gender issues. Actual V7.3 CI not accepted yet.

## Remaining integration
PersonalData parameter IDs: gender 20, friendship 22, ability 26..28, form-count candidate 30. Actual lookup and field associations need independent evidence, not assumed. Mesprit/Cresselia source parameters and pinned PKHeX comparison still require verification. No raw game payload committed; no merge to main.
