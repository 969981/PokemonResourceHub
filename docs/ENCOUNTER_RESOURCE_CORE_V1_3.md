# EncounterResourceCore V1.3 — LGPE native replay and typed PKL / BDSP inventory

Baseline b39406b: seven workflows passed. New tools are implemented; do not mark native replay, Unity extraction or legality verified until actual receipts exist.

## LGPE
- `python encounters/lgpe_native.py --source /local/LGPE_Resources --output /local/lgpe-decoded`
- Uses existing five decoder functions without modifying pinned snapshots. Source blobs and reference JSON blobs must match the manifest; compares regenerated documents semantically, records byte equality separately. Requires the five native and five derived inputs from local pinned checkout/materialization. No new game payloads in Hub.
- `python encounters/lgpe_pkl.py decode /local/encounter_gp.pkl --output /local/gp.json`
- `python encounters/lgpe_pkl.py encode /local/gp.json --output /local/gp.pkl`
- `python encounters/lgpe_pkl.py verify /local/encounter_gp.pkl`
- PKHeX pinned a5311f9f55a84376fd2e2499b25d9fb9640d9f2d: [EncounterArea7b](https://github.com/kwsch/PKHeX/blob/a5311f9f55a84376fd2e2499b25d9fb9640d9f2d/PKHeX.Core/Legality/Encounters/Templates/Gen7b/EncounterArea7b.cs), [EncounterSlot7b](https://github.com/kwsch/PKHeX/blob/a5311f9f55a84376fd2e2499b25d9fb9640d9f2d/PKHeX.Core/Legality/Encounters/Templates/Gen7b/EncounterSlot7b.cs), BinLinkerAccessor and Encounters7GG.
- Header gg, little-endian u16 count, u32 offset array; each area 4 bytes (location, reserved, to-area1, to-area2), each slot 4 bytes (species, crossover flags, min level, max level). Native ZoneID is u64; not a PKHeX location ID. Form is omitted in PKL. Native weights, trainer rank, medium, spawn limits are not represented in PKL.
- Connector inspection of pinned reference GP and GE found 3040 bytes and 35 areas each, first offset 148; reserved byte zero, flag values 0/1/2. Codec CI uses synthetic records. This is reference encoding/decoding only, not native-to-PKL regeneration. Need evidenced ZoneID/location crosswalk, per-area crossover, sky/rare encounters and level normalization rules, including nontrivial level maxima, then byte/semantic and legality comparison.
- Static/gift/trade definitions are C# in Encounters7GG, not a wild PKL; pkNX crosscheck still requires upstream harness data.

## BDSP
- Install UnityPy using the upstream documented compatibility range (record exact installed version): `python -m pip install "UnityPy>=1.20,<2"`.
- `python encounters/bdsp_object_inventory.py --source /local/BDSP_Resources --output /local/bdsp-objects.json`
- Input hashes are mandatory. Report records actual serialized filename, path ID, object type, name, TypeTree top-level fields, errors and dependency version. It fails on empty or undecodable containers/objects; candidate names alone do not establish encounter semantics. The upstream unpacker remains the full extraction tool; no raw data published.
- Next: identify actual encounter objects, recover missing TypeTrees and field mappings, crosswalk BD/SP location and slot types, add typed BDSP codec and legality tests. PKHeX EncounterArea8b uses u16 location, slot type byte, reserved byte and four-byte slot records.

## Gates
ENC-005A: local replay implementation, actual replay pending.
ENC-005B: typed PKL codec implemented; native semantic conversion pending.
ENC-005C: local replay compares decoded references, independent pkNX harness pending.
ENC-004A: targeted Unity inventory implementation; actual execution/object mapping pending.
ENC-007 and ENC-011: pending; no unified DB or dual-Core claim.
