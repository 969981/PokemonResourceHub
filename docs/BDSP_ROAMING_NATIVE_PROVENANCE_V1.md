# V12.5 — BDSP original native provenance

CI 47270910767 at 24ee68a passed. The Marshal graph reports 33 windows,
16 SaveSystem methods and eight cctor slot candidates. Four wrapper tails:
DestroyStructure 36465296 -> 2365792; PtrToStructure 36465664 -> 2364736;
SizeOf 36466256 -> 2365184; StructureToPtr 36466272 -> 2365504.
SaveSystem.Save (31323104) and LoadCore (31324592) contain direct I/O calls.
The graph alone does not prove payload production or disk offsets.

The next audit resolves I/O callee aliases, scans reverse references to the
unnamed wrappers and EncountResult methods, retains field +0x48 accesses,
and tests bounded local reaching definitions of X20. Full entry reachability,
object identity and actual-save evidence remain open. No save writes.
