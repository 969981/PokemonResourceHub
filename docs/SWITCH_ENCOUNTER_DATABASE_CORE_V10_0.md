# Switch EncounterDatabaseCore V10.0 — native movement row-index semantics

## Accepted baseline
V9.8 run 46837514819 succeeded: PB8 1664/1664 in each of roundtrip, RNG, legality and PID mutation rejection. BattleProc capture static anchors 15/15. At V10.0 inspection V9.9 run 46840452489 was still in progress; no probability differential result claimed.

## New static evidence
Actual artifact 15583469662 was downloaded and inspected. SetMovePokeData_ZoneID 32542464 scans encounter table array at +0x40, reads each row's zone id at +0x10 (32542644), compares requested zone (32542648), increments W21 on mismatch, and writes **W21 row index** to managed roamer record +0 (32542744). Missing zone returns without write. PKHeX serialized field name ZoneID is not proof of semantic identity; native runtime serialization still needs verification.

MovePoke_NextZone 32544704 checks record +0x1c ==1 (32544928..32544936), RandomValue(16) 32544948, zero calls MovePoke_RandomZone(index) at 32544808, nonzero reads current row index at 32545016, draws RandomValue(row+0x14) at 32545080, reads neighbor array row+0x18, then zone id at 32545140 and calls the zone setter 32545148. MovePoke_RandomZone(index) 32543728 checks active status, calls RandomRange(1,table count) at 32543928 and writes signed remainder of current index + drawn offset modulo table count (32544040..32544056). Actual interval, distribution, serialized table mapping, and global encounter probability are not verified. Reference accepts only synthetic valid rolls and positive nonzero offsets smaller than table count; no claim about actual RNG endpoint.

## Implemented
9613d55 adds reference and exact 28 operand + 5 direct call anchors across three original windows. 45af6c5 adds four regression tests for first-match zone lookup, invalid/missing neighbors, cyclic movement, inactive status and anchor mutation. dbf3498 wires static gate into CI. No source binaries or generated PB8 committed. No main merge.
