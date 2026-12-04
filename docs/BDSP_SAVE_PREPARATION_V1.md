# BDSP V12.9 — native save preparation boundaries

CI 47281582467 at 08fd95a passed. The focused field report pins
PlayerWork._writeSrcBuffer, definition 4178, Byte[], instance offset 0x820,
and Dpr.Field.EncountResult.MP_SaveIndex, definition 11072, Int32, offset 0x48.
The latter constructor uses MOV W8,#-1 / STR W8,[X19,#0x48].
Two save paths use X19 from entry X0, then prepare a 0x7b8-byte source at
X19+0x18 and pass X19+0x820 by reference to the conversion call and hash.
The shared helper targets are 24326088 and 27837168; their semantics are open.
The PlayerWork constructor stores X1 to +0x820 at 47146944.

The new audit replays isolated native argument approaches (not callee
execution), tests the constructor store in synthetic memory, extracts
helper windows and direct references, and traces the buffer constructor
store source. CI pending. Disk offsets, real save reads and full runtime
object identity remain unverified. No real save writes.
