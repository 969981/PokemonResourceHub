# Switch EncounterDatabaseCore V9.2 — native RareType arithmetic and identity references

## Accepted evidence
V9.0 46816271031 and V9.1 46816851823 completed success. V9.1 caller traits 25/25, fixed reconstruction 96/96. Read artifact 15573289085 directly. Seven first-hop correction references, 24 second-hop references. CoreParam.GetID 33859168, SetID 33859248, GetRareType 33858976, SetRareType 33859872; CalcTool.CalcRareColorTypeByID 38460352. Direct correction users include MysteryGiftWork.CreatePokemonParam and CoreParam.SetRareType. SetRare in ResultSetUpWildBattle is guarded by byte [x20+0x38], does not alone establish capture ID conversion.

## Exact RareType helper
CalcTool.CorrectColorRndForRareType 38460640, 240-byte original window SHA256 b4b64d5022a6f21d399e000368a01c0e37b460342716dd681a6595cff443131b, signature (id,rnd,type).
38460704 tst w21,#0xff; zero goes to normal tail at 38460876.
38460712 eor w8,w20,w20,lsr #16; 38460720 cmp w9,#1; 38460724 eor w8,w8,w19; 38460728 cset w9,eq; 38460732 eor w8,w8,w9; 38460748 bfi w19,w8,#16,#16. The requested type 1 constructs XOR 1; type 2 constructs XOR 0. 38460780 CalcRareColorTypeByID; 38460800 original ASSERT.
CoreParam.SetRareType first reads current rare type 33859936, compares low byte at 33859944 and returns on equality. Otherwise reads Accessor.GetID 33859976 and GetColorRnd 33859992, calls correction 33860048, forwards result to Accessor.SetColorRnd tail 33860076. This matches the structure of PKHeX GetRevisedPID; actual capture caller and enum classifier still need independent execution.

## Changes
80f8f83 extends identity writer reverse refs, keeps all direct references and bounded owner candidates. e332539 adds 240 original RareType boundary vectors: 80 normal tail argument checks, 160 BFI result checks. Stops before original classifier/assertion or at normal tail; no native full-return claim. b7c8991 adds CI and artifact. 14f5d33 adds pure reference tests and nine category transitions. New CI pending; previous accepted proof is not promoted to full native capture equivalence. No raw game binary committed, no main merge.
