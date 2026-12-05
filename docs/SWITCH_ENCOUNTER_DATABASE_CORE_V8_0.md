# Switch EncounterDatabaseCore V8.0 — roaming save provenance

## Accepted prior native evidence
Read run 46795255959 job 143167671046, previously accepted native call windows:
- SetMovePokeData at 32541536: GetMonsNo calls 32541612/32541752, GetPersonalRnd 32541700, GetHp 32541824, GetLevel 32541884, GetSick 32541932; multiple PlayerWork.get_Enc_SV_Data calls.
- FukkatuMvPoke: CreateSimpleParty 32545780, GetMemberPointer 32545792, SetMovePokeData 32545800.
- EvCmdAddMovePoke: GetRandom 46654288, CreateSimpleParty 46654380, GetMemberPointer 46654392, SetMovePokeData_Status 46654412, SetMovePokeData 46654428.
These are observed calls, not proof of a persisted EC offset, seed reuse, fakeTID or capture PID conversion.

## Implemented
New bdsp_roaming_save_provenance.py scans exact pinned text for signed AArch64 direct B/BL targets: save accessors, generator entry, EC getter, color correction and metadata roaming methods. Records target and callsite, nearest metadata entry only as a bounded owner candidate. Extract selected caller operands, named direct calls, window hashes, metadata fields for roaming/save types and seed-like field names. Recover offset candidates using prior six-anchor registration evidence. Require three previously observed callsite anchors, keep unresolved ownership/layout explicit. Unit tests for signed branches and conservative ownership. New derived JSON artifact runs before exploratory PersonalData audit.
V7.6–V7.9 were queued at inspection; actual V8.0 CI pending. No raw binary committed, no main merge.
Next: prove producer/store/load chain for EC with actual field operands, then trace save-to-seed and fakeTID/capture conversion. PKHeX model is a reference only.
