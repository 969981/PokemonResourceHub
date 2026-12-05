# Switch EncounterDatabaseCore V5.8 — BDSP native roaming generator audit

## V5.7 accepted caller evidence
Encounter manifest run 46604244460, job 142492854078, passed. Artifact 15465052957 (BDSP-RoamingEncounterCore-V1-evidence).
Both CreateSimpleParty callsites (EvCmdAddMovePoke RVA 46654380; FukkatuMvPoke RVA 32545780) have identical raw candidates:
x0=[481,488], x1=50, x2=0, x3=1, x4=0, x5=255, x6=65535, x7=255.
SP+0 (16 bits)=65535, SP+8 (16 bits)=0, SP+16 (16 bits)=0, SP+24 (8 bits)=3.
FukkatuMvPoke also has SP+32 (64 bits)=0; not counted among the 12 managed arguments.
These observations establish caller constants, not complete path correlation or callee semantics.
Pinned PKHeX reference has both species at level 50, location 197 and three flawless IVs. Native talentVNum argument agrees independently; native location and IV generation implementation remain unverified.

## V5.8 changes
- Strict regression gate requires the two exact call RVAs, all eight register candidates and four stack slots with observed widths. Reference IV count must match raw talentVNum.
- New generator audit verifies the CreateSimpleParty method identity (RVA 46377280), static signature, native method table coverage and bounded window hashes.
- Tracks argument origins across CFG joins conservatively, frame-relative incoming stack loads, register moves and callee-saved registers. Reports candidate comparisons, named direct calls and relevant child call windows.
- Incoming-stack read provenance assumes no aliasing writes; not a runtime or exact callee semantics proof. Indirect calls and function boundaries are unresolved.
- Added synthetic frame-offset forwarding test and strict contract negative test.
- CI publishes BDSP-RoamingGenerator-V1-evidence with derived JSON only. Real V5.8 CI pending.
- No original game binary or data entity committed.

## Remaining
BDSP-183: prove sentinel values 255/65535 through actual generator branches; BDSP-184: follow talentVNum to IV selection, including RNG and uniqueness. BDSP-181: index/species path correlation. BDSP-155C: RandomValue interval and comparison direction. BDSP-157: save layout. SW-002: ZA native PKL.
