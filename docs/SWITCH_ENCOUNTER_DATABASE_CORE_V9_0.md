# Switch EncounterDatabaseCore V9.0 — capture identity search and roaming probability gate

## Accepted artifact evidence
Read original V8.7 artifact 15570924901 (run 46812524311) in the working container. Five direct correction references:
- 33859524 CoreParam.SetRare (33859264) -> CorrectColorRndForRare (38459808).
- 33859812 CoreParam.SetNotRare (33859568) -> CorrectColorRndForNormal (38459456).
- 33897168 / 33897212 Factory.FixInitSpec -> normal / rare correction.
- 38460876 tail B from CalcTool.CorrectColorRndForRareType (38460640) -> normal correction.
The last helper is a new capture identity research root. No capture-specific caller is proven by these five references. OnPostBattle directly calls set_capturedPokemon at 46384612 and IsRare at 46385268; neither proves the original ID rewrite.

Pinned PKHeX Roaming8bRNG.cs blob 0c01221c6563ad3a52ce36a9a00997885875e770: GetRevisedPID compares original fake-TID shiny category to actual-TID category. Equal categories preserve PID. If originally nonshiny and category changes, XOR 0x10000000. Otherwise preserve PID low half and reconstruct high half to achieve XOR 0 (square) or 1 (star). This is PKHeX reference behavior only; native RareType helper/capture path still needs execution.

## Native encounter gate
Actual CheckMovePokeEnc operands: 26953352 mov w0,#0x64; 26953360 BL RandomValue; 26953408 mov w1,#0x2d; 26953420 BL FieldCommonParam.get_Item; 26953424 SCVTF s1,w20; 26953428 LDR s0,[x0,#0x10]; 26953432 FCMP s0,s1; 26953436 B.GT 26953620; 26953620 MOV w0,#-1, followed by epilogue and RET at 26953640. For ordered finite inputs, reject if configured rate > random; otherwise continue. With configured rate 50, R>=50 passes this gate. RandomValue range and final overall encounter probability not established. On pass, RandomRange(0,2) at 26953452 then candidate flag check at 26953472/26953476. No universal probability claimed.

## Implementation
0335699 extends the original save audit with RareType/SetRare/SetNotRare identity anchors, first and second direct reverse references, bounded owner windows and metadata identity method candidates. Nearest metadata entry remains only a candidate owner; indirect edges and capture execution unresolved. CI 46816271031 queued. V8.9 fixed roaming replay 46815150669 was in progress at last inspection. No raw game binary committed; no main merge.
