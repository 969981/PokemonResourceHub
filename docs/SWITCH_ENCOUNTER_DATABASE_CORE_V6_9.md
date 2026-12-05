# Switch EncounterDatabaseCore V6.9 — native identity and shiny evidence

V6.8 run 46777324925 was queued at initial inspection; 384 combined IV/ability vectors are not yet accepted. V6.7 run 46694823027 remains the accepted IV gate (192/192, 64 duplicate-draw cases). Read back its RNG evidence artifact 15513122637 and verified the ability immediate anchors.

## Native identity evidence
FixInitSpec compares personalRnd (offset 32) and id (offset 48) with -1 at 33896664/33896676 and 33896712/33896780. rareRnd (offset 40) is compared with 0x1ffffffff at 33896804. rareTryCount (offset 69) is read and used in count comparisons. Named helpers: CalcTool.IsRareColor RVA 38459280, CorrectColorRndForNormal RVA 38459456, CorrectColorRndForRare RVA 38459808. Do not infer all sentinel semantics or execution order from the callsite list.

## Implementation
- Identity-check helper method ownership, signatures, window hashes and complete operand evidence.
- Probe 40 predicate boundary vectors spanning XOR 0,1,7,8,15,16,31,32,255,65535 across four ID values; discriminate thresholds 8/16/32 only after all calls return canonical booleans and both outcomes occur.
- Probe 80 correction calls and preserve actual output and XOR, including runtime-dependent failures.
- Replay 45 EC/ID input cases in the bounded seeded region 33896660..33896788 with synthetic pFixSpec and initialized RNG wrapper. Trace raw calls and state, retain unresolved execution paths rather than inventing results. Input order and generated values are not yet acceptance claims.
- Add predicate unit tests and CI artifact before the ability gate. This is exploratory; no claim of full Pokemon generation, EC/PID order, correction semantics, or runtime verification. No raw game payload committed.
