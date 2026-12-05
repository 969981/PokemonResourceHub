# Switch EncounterDatabaseCore V9.3 — original owner identity and rare type preservation

## Accepted evidence
CI 46824432412 job 143265876989 success: RareType boundary replay 240/240 (160 BFI arithmetic, 80 normal tail arguments). Artifact 15577981371. Identity scan artifact 15578131075: 92 direct references (GetRareType 31, GetID 56, SetID 1, SetRareType 2, CalcRareColorTypeByID 2). SetID's sole direct reference is SetMyStatus 45796860. SetRareType also called there at 45796896. All claims limited to direct B/BL references in pinned text, not indirect calls.

## Original SetMyStatus
Artifact readback window 45796768, 208 bytes, SHA256 5630b7ac3eadcfcfb225f427f20f20f170e20df01b697f2a9d4d2938f5772a07. Metadata method index 33447, static, pParam and pMystatus. At 45796808 load name pointer from pMystatus+0, 45796812 load ID from +8, 45796796 load byte +0x10 and XOR 1 at 45796804. StartFastMode 45796820; GetRareType 45796836 saves original type in W23 and low byte W25; SetID 45796860 receives W24; GetRareType 45796872; compare 45796876, equal branches to 45796900; otherwise move saved W23 into W1 at 45796888 and SetRareType 45796896. SetParentName 45796912; SetParentSex 45796928; EndFastMode tail 45796964. Static old-type preservation is confirmed, exact capture caller not yet established.

CoreParam.GetRareType at 33858976 reads Accessor ID, ColorRnd, CassetteVersion, IsEventPokemon then branches to CalcRareColorType 38460176. This wrapper must be inspected before asserting universal equivalence to CalcRareColorTypeByID.

## Implemented
42ffe7e adds exact signature, hash, eight calls and eight operand anchors, reverse B/BL scan for SetMyStatus and bounded caller windows plus CalcRareColorType wrapper.
9c891df adds 80 full-return classifier samples across four IDs, four low halves and XOR boundaries 0/1/15/16/65535, based on original CalcRareColorTypeByID 38460352, 288-byte window SHA256 29141d45d3585398e2ca36f417e771719755c333afcfc355b0560cc04fefb7d1. Synthetic initialized metadata is explicit. Pending new CI. No raw binaries committed, no main merge.
