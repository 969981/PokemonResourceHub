# Switch EncounterDatabaseCore V10.4 — battle dispatch and enum candidates

## Accepted baseline
Run 46876104811 job 143442567089 succeeded. Lifecycle evidence: 33 operands, 24 calls, four extra trigger refs; 256 event-add, 256 league, 2 walk predicate replays all accepted. Actual provenance artifact 15600879967 read back. Native runtime lifecycle remains unverified.

## Original battle dispatch evidence
OnPostBattle 46383280, bounded 4096-byte window SHA256 4765b24e0e609113c93a9a1d66f4f8923645b4added6cd887bc5bcc9e7060d1b. Reads field +0xd4 at 46384372, compares 5, non-equal branches 46385804, equal enters capture path 46384384. Capture object GetMemberPointer 46384412, set_capturedPokemon 46384612, state3 write 46385032 guarded IsMovePokemon. Separate result branch state2 46386060. Persistence path 46386312 compares +0xd4 to 1, equal skips to 46386448, otherwise proceeds to IsMovePokemon gate and GetMemberPointer, SetMovePokeData(init=false), JumpMovePokeAffterBattle. These are numeric branch facts, not complete outcome labels. Two native jump tables: 0x3ddab08, 4 byte entries, base 46385620, dispatch 46385584..616; 0x3ddab0c, 7 halfword entries, base 46385520, dispatch 46385488..516. Table bytes and exact target mapping pending new CI. SetMovePokeData_Status status parameter type_index 45061 both overloads.

## Implementation
8ce3cd1 adds actual table read/decode, 18 table-dispatch and 18 guard boundary cases using original ARM64 and synthetic live-ins; field-offset registration and existing metadata enum inventory join for BATTLE_SETUP_PARAM fields +0x10,+0x14,+0xd4,+0xda,+0x158 and setter status argument. Candidate metadata match via byval type index is not full runtime type binding. 6ce69a2 adds CI and report artifact. New code has not yet passed CI. No raw game files or save payload committed; no main merge.
