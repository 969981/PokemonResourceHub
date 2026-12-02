# Switch EncounterDatabaseCore V8.1 — independent roaming save reference

## Actual evidence
V7.5 accepted job 143167671046: native SetMovePokeData 32541536 (116 reachable instructions), GetMovePokeData 32542000 (56) and 32542224 (48); CheckMovePokeEnc 26952960 (176) directly calls the latter at 26953152 and 26953288. These are prior CFG-window observations, not full function boundaries.

Read pinned PKHeX revision a5311f9f55a84376fd2e2499b25d9fb9640d9f2d:
- EncounterSave8b.cs blob cb703c3f6141e0af1d265dde5dbfc2f8763994c8.
- SAV8BS.cs blob b73adce551eccc832d1aaef9ff312bf2b353b401.
- EventUnlocker8b.cs blob 6d6b8e4198df93ffd6b3a464218f4d65b5b52b04.

The serialized ENC_SV_DATA reference is at 0x8F97C, size 0x188. Roamer1 (Mesprit) relative 0x13C/absolute 0x8FAB8, Roamer2 (Cresselia) relative 0x15C/absolute 0x8FAD8, each 0x20 bytes. Fields: ZoneID +0x00 int32, Seed +0x04 uint64, Species +0x0C uint32, HP +0x10 uint32, Level +0x14 uint8, Status +0x18 uint32, Encount +0x1C uint8. Unnamed offsets +0x15..17/+0x1D..1F retained as unknown. Verified all 14 getter/setter pairs against the exact source, checked nonoverlap and block boundaries. The PKHeX reset implementation clears flags 249/420 or 245/532, respectively, and sets the corresponding Encount to zero. These are reference semantics, not native status proof.

Machine-readable reference: BDSP_ROAMING_SAVE_REFERENCE_V1.json. Important distinction: serialized Seed is uint64, whereas PKHeX roaming legality consumes uint32 EC. Do not infer a zero extension or native load/reseed until actual producer and consumer operands are available. Do not equate serialized packed offsets to managed IL2CPP field offsets.

V7.6 through V8.0 were all queued at inspection. Only docs/JSON changed this round to avoid intentionally triggering another encounter-manifest audit. No original binary committed, no merge. Next: use V8.0 operands/metadata field candidates to close GetPersonalRnd store, corresponding getter, runtime-to-serialized conversion, and seed propagation.
