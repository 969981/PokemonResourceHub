# Switch EncounterDatabaseCore V5.1 — opcode crosswalk and CFG audit

Observed V5.0 run 46585294485 passed. Original metadata: 1721 enum types, 30359/30359 integer constants decoded. NAME type index 11243 has 1236 members and distinct values; 866/867 observed leading type-0 values overlap, 648 unique normalized enum/handler name matches. These are not native dispatch proof.

New opcode SQLite projection preserves all 64745 command identities, including four empty commands, and verifies frequency replay against 64741 leading type-0 values. Each opcode records all enum aliases, handler candidates and actual native method RVAs. Focus encounter-related commands include operand-type shape histograms, not guessed species/levels. Native relocation audit votes for opcode-indexed pointer arrays while excluding the known method RID table to avoid false positives. Absence of a direct pointer array does not disprove delegate/switch-based dispatch. CFG audit traverses direct branches and fallthrough within previously decoded bounded ARM64 windows; indirect branches, exact function boundaries and runtime behavior remain unresolved. New CI pending. No game payload committed.

Next: inspect actual dispatcher registration/call path and resolve Arg operand reads and field configuration parameters.
