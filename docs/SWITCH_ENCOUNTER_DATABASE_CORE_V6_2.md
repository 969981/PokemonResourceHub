# Switch EncounterDatabaseCore V6.2 — IV array and RNG callsite provenance

V6.1 run 46635660014 was still in progress at the start of this round; its log download returned 404 before completion. V6.0 is the most recent accepted native evidence used here. Do not claim the V6.1 primitive results before reading the completed job.

## Implementation
- Extend the existing RNG audit with CFG must-equal register provenance for InitialSpec.talentPower (offset 72), array references, indexed address producers, RNG return sites, array reads and writes, comparison and subsequent conditional branch candidates. Static producer tags are not concrete loop iteration values.
- Associate structural backward edges with RNG callsites, array accesses and comparisons inside their address intervals. These are not proof of a natural loop or deduplication semantics.
- Pin ten independently observed V6.0 RNG callsites: two bound-6 selection calls, six seeded bound-32 calls, two bound-25 nature calls. Reject site, target or bound drift.
- Extend six RNG wrapper windows into named direct and external unconditional tail transfer targets, depth 2, up to 32 additional windows. Preserve unknown targets, incomplete windows and pending frontier. Record exact operand text and hashes in derived JSON; do not commit native payloads.
- Add synthetic RNG-to-array store/read/comparison and callsite drift tests to the existing CI.
- No runtime field layout, recurrence, exclusive bounds, duplicate rejection, or fixed-seed replay asserted. Local Capstone is unavailable; real CI remains the acceptance gate.
