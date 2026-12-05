# BDSP V13.2 — original converter offset composition

CI 47295584625 at c4a8e51 passed. The first-record native replay passed
4/4. SaveData to-native call 1754056 passes X1 = X19 + 0x8f97c to
ENC_SV_DATA to-native 1982576. SaveData from-native call 1757492 passes
X0 = X20 + 0x8f97c to ENC_SV_DATA from-native 1983136.
The second 32-byte element copy is at 1982824–1982840 and uses output
X12+0x20/+0x30, where X12 was output+0x13c. Hence relative offsets
316 and 348 compose to 588472 and 588504 in the native SaveData buffer.
These match the pinned PKHeX reference, independently at the instruction
level. Actual disk file identity and end-to-end serialization remain open.

New audit checks six parent call-boundary cases, eight two-record copies,
three null/short-array guard cases, and preserves entry-to-base reaching
definitions as a separate criterion. The guard tests stop at the branch
target without assuming downstream exception behavior. No real save read
or write. New CI pending.
