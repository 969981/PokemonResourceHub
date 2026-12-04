# BDSP V13.9 — original seed producer
2026-12-04. CI 47341399030 at a75318a passed. X22 uniquely derives
from entry X6 at 46389608, seven UInt64 dual stores passed.
SetMovePokeData calls CoreParam.GetPersonalRnd at 32541700, then
MOV W8,W0 at 32541720 zero-extends the low word, storing X8 at
array base + 32*slot + 36. This is the record's +4 seed field.
New audit checks the registered getter return type and replays 14
valid stores and 14 out-of-range branch cases. It resolves exact
Accessor.GetPersonalRnd and SetPersonalRnd metadata, native windows
and named child calls. No all-writer or EC equivalence claim.
The synthetic high-word inputs test instruction width, not valid
UInt32 getter returns. CI pending. No real save read or write.
