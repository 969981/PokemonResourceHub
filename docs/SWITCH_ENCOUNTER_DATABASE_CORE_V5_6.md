# Switch EncounterDatabaseCore V5.6 — bounded native constant propagation

Observed V5.5 run 46601160779 passed. FieldCommon.ParamIndx names all 281/281 slots; index 44 MVPokeEncMoveRate=30.0 (0x41F00000), index 45 MVPokeEncRate=50.0 (0x42480000). CheckMovePokeEnc calls RandomValue(100), FieldCommonParam.get_Item(45), RandomRange(0,2), with SCVTF and FCMP observed. The random function's interval and comparison branch still require proof.

EvCmdAddMovePoke FMOV s0,w8; FCVTZS w19,s0. CreateSimpleParty signature: monsNo0,level0,monsNo1,level1,party,sex,seikaku,sex1,seikaku1,form0,form1,talentVNum. At the event call, w1=50,w2=0,w3=1,x4=0,w5=255,w6=65535,w7=255. Native immediate species candidates 481/488 in both creation and revival; revival contains level candidates 50/60. No index/species or species/level pairing inferred.

New constant-flow audit rechecks original code-window hashes and analyzes four bounded ARM64 windows with a finite may-value lattice, CFG joins, conditional-select unions, conservative register clobber handling and plain SP-relative stack stores. Unknown values are not defaulted to zero. No correlation among different registers, branch feasibility, indirect control flow or exact function boundary is claimed. Includes unit tests for join behavior and register aliases. Real CI pending. No original game payload committed.
