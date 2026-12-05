# Switch EncounterDatabaseCore V10.3 — roaming lifecycle predicates

## Accepted baseline
Run 46857356049 job 143377266398 success, transition matrix artifact 15592817255: 1682 entries, 3904/3904 weighted branch enumerations, 58 row sums. API-contract conditional model, not actual engine RNG state. Original provenance artifact 15591353512 downloaded and inspected.

## Native triggers and state evidence
FieldManager.OnZoneChange 24743104 signature walk; W1 saved to W20 at 24743140, TBZ bit0 at 24746204 skips NextZone call 24746212. UI_onWazaFly calls RandomZoneAll 24786100, then forwards zone argument W19 at 24786104 and calls PlayerEqualZoneNextZone 24786112. Other direct refs: UI_SelectWaza tail 24782384, CheckEncount 24765008, StartSweetEncount 24788576. DendouiriWork.GameClear calls FukkatuMvPoke at 28006584.
IsMovePokeData_ReActive 32543168 reads record +0x1c, compares 3, CSET NE: permits event add unless state 3. EvCmdAddMovePoke uses predicate 46654256/260, sets 1 at 46654412, calls SetMovePokeData with init=true at 46654428, randomizes zone at 46654440.
FukkatuMvPoke 32545424 checks state 2 at 32545672; constructs species 481/488 at level50 with 3 guaranteed IVs; init=true SetMovePokeData 32545800, writes 1 at 32545880 and randomizes zone 32545884. SetMovePokeData init=true writes HP999; otherwise GetHp, at 32541804..32541832. No claim HP999 represents actual in-battle HP.
OnPostBattle sets capturedPokemon 46384612, tests IsMovePokemon 46384916 and writes state3 46385032. Another branch tests IsMovePokemon 46385944 and writes state2 46386060. Exact battle-result enum dispatch remains unresolved. Later roaming path reads member 0 of party array slot 1, persists param with init=false 46386404 and calls JumpMovePokeAffterBattle with player zone 46386444. Jump compares GetMovePoke_ZoneID output to given zone and randomizes matching records. Numeric state labels are not asserted to be exact original enum names. State0 initialization and complete serialization remain open.

## Implemented
b51a618 pins 33 operands, 24 direct calls and four additional trigger references across eight windows plus walk metadata signature. 109f95d adds reference tests over all 256 byte values; 87a7c7b wires CI. 0934f14 adds 514 original ARM64 segmented predicate cases (256 event add, 256 league, two walk), using synthetic input memory/registers and explicit entry stack. 1346c36 allows X8 live-in only in addition to existing X19..X28. New CI pending. No full native lifecycle or save write claim, no main merge.
