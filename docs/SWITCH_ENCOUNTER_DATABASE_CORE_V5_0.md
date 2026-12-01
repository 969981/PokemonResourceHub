# Switch EncounterDatabaseCore V5.0 — event enum constant audit

Baseline V4.8 observed: 856 script assets, 13139 scripts, 64745 commands, 140772 arguments, 17328 strings, 867 distinct leading type-0 values, 4 empty commands. V4.9 native call-window CI remains in progress at initial inspection (46584859212); no final result claimed here.

New audit parses v24.2+ FieldDefinition, FieldDefaultValue and constant data sections using original pinned metadata. It identifies enum types via TypeDefinition flags and field ranges, decodes fixed-width integer constants using primitive type indices or the enum underlying type, and ranks Assembly-CSharp enum candidates by observed type-0 values and normalized EvDataManager.EvCmd method names. A name match is not dispatch proof. No forced opcode assignment, no inference of encounter level/location from unrelated integer operands. A synthetic test covers normalized matching and ambiguous handlers. CI uses the already losslessly replayed event SQLite. All generated reports are temporary; no original or derived game payload committed.

Next: inspect actual interpreter dispatch code, validate enum-to-handler pointer mapping and resolve operands for encounter commands.
