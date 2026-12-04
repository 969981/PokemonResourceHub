# BDSP V14.2 — header metadata and independent PB8 byte cross-check
2026-12-04. V14.1 encounter CI 47365542275 was still running; seven other
workflows passed. The new audit gates on the actual 18 storage and eight
pointer-selection results, enumerates registered CoreDataHeader/CoreData/
CoreParam/Accessor fields with types and bounded named method windows.
Managed offsets are not PB8 file offsets.

Pinned PKHeX a5311f9f55a84376fd2e2499b25d9fb9640d9f2d:
PB8.cs blob 92805df3c83d6c7f8dbd028f3908279cc878090c inherits G8PKM.
G8PKM.cs blob 38f699bea4faf338283cb091d8e638a5b0374205 defines EC as
little-endian UInt32 at byte zero. Roaming8bRNG.cs blob
0c01221c6563ad3a52ce36a9a00997885875e770 uses EncryptionConstant as the
seed and excludes int.MaxValue. This is independent reference behavior,
not proof of original game export equivalence. Add Git blob checks and
an explicit raw byte-zero comparison for each of the existing 1664
synthetic PB8 consumer cases. No real save or original game export
verified. CI pending.
