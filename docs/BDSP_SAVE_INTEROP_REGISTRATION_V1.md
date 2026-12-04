# BDSP V13.0 — original interop registration candidates

V12.9 encounter CI 47286780904 was running during this iteration.
No new preparation replay result is claimed.

Prior native evidence identifies SaveData (4180), ENC_SV_DATA (5231),
MV_POKE_DATA (5228), and two shared preparation/conversion call targets.
The new audit resolves target type pointers from the existing registered
type table. It searches relocation references to the 45-module array for
preceding count-pointer pairs, checks a seven-pointer interop-row layout
hypothesis against file-backed data, code pointers and registered type
pointers, and independently searches direct target-type relocations.
Neighbor row matches and bounded helper windows are retained separately.

A zero-result scan is permitted; it is not proof that no interop data exists.
The layout, live registration, generated converter identity and serialized
offsets are not yet proven. Synthetic unit tests exercise shape filtering,
relocation references and count-pointer anchoring. CI pending. No real save
files are read or written.
