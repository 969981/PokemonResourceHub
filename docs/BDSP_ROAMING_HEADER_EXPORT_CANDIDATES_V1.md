# BDSP V14.3 — individual header export candidate audit
2026-12-04. V14.1 CI 47365542275 passed eight workflows and confirmed
18 storage combinations, eight pointer selections, 134 local executions.
Its existing 1664 PKHeX synthetic consumer cases passed. V14.2
47367726680 was still running, so no new header metadata or byte-zero
check acceptance is claimed.

Add signature-based candidate selection for six Pml.PokePara owners.
Registered byte[] return/parameters, byref byte[] and unresolved pointer
carriers are distinguished from name-only hits. Retain bounded native
windows, direct and indirect edges, and candidate copy accesses. Follow
named direct byte-carrier callees one hop. No method name or load/store
offset alone establishes PB8 file layout. Add three focused unit tests
and gated CI artifact. New CI pending, no save or exported individual
read or modified.
