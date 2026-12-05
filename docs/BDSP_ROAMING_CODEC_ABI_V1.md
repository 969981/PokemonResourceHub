# BDSP V14.7 — codec return ABI and fail-closed differential
2026-12-05. V14.5 CI 47460132060 passed eight workflows. Detailed
artifact output recorded ten copy matches, 15/15 Encode, 15/15
Decode, but only 5/15 checksum comparisons because raw W0 was
compared with a UInt16 reference. Native registered CalcChecksum
return kind 7 (UInt16), pointer and UInt32 size; Encode/Decode
return Void and accept pointer, UInt32 size and UInt32 key.
Original W0 is the full sum; caller STRH writes the lower word.
All 15 prior checksum rows match after applying the declared
UInt16 return width, including unchanged full memory. This is
a retrospective interpretation of existing logs, not new CI.
Fix requires exact registered signatures, preserves raw W0 and
interpreted return, and makes the 45-case differential a strict
gate (complete unique Cartesian vector set, full memory hashes,
return status and checksum ABI). Artifact is written before the
gate so failure details are retained. Two focused tests added.
V14.6 CI 47462560561 was still running; its 125 inverse-copy
vectors are not yet accepted. External MemCpy, complete runtime
codec/serialization and genuine save verification remain open.
