# Switch EncounterDatabaseCore V3.4 — BDSP room coverage candidates

V3.3 Encounter manifest audit passed, run 46552672788. Independent actual pinned source/reference inspection: UgPokemonPos ZoneID 543..617 exactly, same set as each edition's reference locations. For each of 20 RandMark IDs, construct per-edition species set: ordinary region FileName rows with version in (1,edition) and any positive flagrate, union same-ID special rows with version in (1,edition) and positive Dspecialrate/Pspecialrate. Score each room by summed symmetric differences across both editions. All 75 have zero-difference candidate; 38 unique RandMark, 37 tied; all 75 have unique ordinary region table across their best candidates. Group 20 is not a best candidate. This is reference-correlated static inference, not an independent native room map or runtime encounter proof.

Candidate group histogram: (1,2) 20; 3 5; (11,13) 4; (7,18) 8; 4 7; 5 6; 6 5; (8,16) 5; 12 3; 10 4; 9 4; 15/14/17/19 each 1. All ties retained. Exact location IDs emitted by local audit.

Nonbase slots only species 422 form1 and 423 form1, 16 per species per edition, all at locations 591/595/604 (region UgEncount_04); union level ranges 29–33,33–37,36–40,39–43,42–46,50–55,58–63. This does not establish actual native form conditions. Ordinary region zero-weight filter is an inferred candidate policy. No reference-derived mapping promoted into native layer.

Run:
```sh
python encounters/bdsp_room_audit.py --db /local/db-v32/encounters.sqlite --output /local/bdsp-room-audit.json
```
Added real-input CI audit, synthetic tests. New Python run pending CI; no derived data committed. Next: locate native room consumer/source, distinguish tied IDs, recover per-stage level and form expansion, compare slot multisets, then independent generation.
