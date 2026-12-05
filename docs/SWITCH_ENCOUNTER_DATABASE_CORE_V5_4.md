# Switch EncounterDatabaseCore V5.4 — roaming native operand/config evidence

Observed V5.3 CI 46587681227 succeeded. Opcode 635 appears in d15r0101 / ev_d15r0101_legend_01 at command 21 with type 1 data 1065353216 (0x3F800000), and d27r0103 / ev_d27r0103_ai at command 36 with type 1 data 0. IEEE754 reinterpretations are 1.0 and 0.0; runtime conversion/index semantics are not verified. Unknown -1 occurs at 30 first, 54 interior, 4 last positions; 25 adjacent pairs and 23 next opcode 777. It is not exclusively a script terminator.

MetadataUsage: 44454 lists, 151179 pairs, 53071 referenced destinations; no direct MethodDef usage of 1126 EvCmd handlers found. MethodSpec/indirect dispatch remains unresolved.

New native operand audit reports floating conversion instructions and conservative adjacent immediate assignments at selected direct call sites in six known roaming/level functions. No full register dataflow, CFG or semantic probability proof. New FieldCommonParam inventory searches exact metadata fields and actual pinned gamesettings/masterdatas object names/TypeTrees, attempts strict complete decode only for candidates and reports no-match explicitly. Both are real-source CI steps, pending. No source binaries or decoded payloads committed.
