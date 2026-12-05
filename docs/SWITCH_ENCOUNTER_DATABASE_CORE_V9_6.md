# Switch EncounterDatabaseCore V9.6 — capture coroutine ownership

## Accepted results
Run 46832793452 job 143293771915 succeeded: version/event wrapper 960/960, ordinary classifier 80/80, correction 240/240. Artifact 15580978921. Capture entry 12 call + 5 operand anchors, artifact 15581622555.
Read artifact 15581622555 locally: 73 windows, 47417 method entries. SetFromCapture overload 45797168 has exactly B 45796112 and three NOPs in its 16-byte window (SHA256 44e9878d5e6b558a76d622d62584154f199fe0089f304df1e620fd25c198e761). Main implementation third param placeNo; overload third param zoneID. No arithmetic conversion in overload.
Eight direct BL references to overload: <FinalizeCoroutine>d__34.MoveNext 25684448 (entry 25682320); RenkeiData.Get_1 26896076, Get_2 26896492, Get_3 26896796; EvDataManager.EvCmdAddPokemon 46563980 and EvCmdAddPokemonUI 46564884; <>c.<UpdateTargetScene>b__84_0 47010332; PlayerWork.CreateAlpha1Party 47128048.
The previous method-name filter omitted MoveNext: confirmed no 25682320 window in artifact. Do not infer coroutine belongs to battle solely from its name. OnPostBattle at 46384604 moves x23 into x0, 46384612 calls PlayerWork.set_capturedPokemon; this alone does not prove SetFromCapture identity chain.

## New implementation
eb8b54f explicitly includes MoveNext in upstream windows and resolves nested type ownership via metadata nested index table (header 128, candidate TypeDefinition nested start+52/count+76), validating bounds, unique parents, and cycle rejection. Emits complete declaring type chain, exact callsite, operand context and direct calls. Actual original table interpretation and enclosing type still need CI.
8bf42e8 adds synthetic three-level ownership test and duplicate-parent rejection. No capture runtime claim. V9.5 fixed roaming 416-vector run 46834137399 remains in progress at inspection. No raw binary committed, no main merge.
