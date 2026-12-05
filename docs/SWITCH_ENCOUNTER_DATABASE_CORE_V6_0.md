# Switch EncounterDatabaseCore V6.0 — native Pokemon generator field and RNG evidence

## Accepted V5.9
Run 46607796676, job 142504915952 passed. Metadata field counts: InitialSpec 22, CoreParam 7, PokemonParam 2. Eleven object store candidates associated with the same allocation site 46377448, passed as InitialSpec receiver and PokemonParam spec argument. Six first-member parameter offset anchors: monsno 56 (4 bytes), formno 60 (2), level 62 (2), sex 64 (2), seikaku 66 (2), talentVNum 84 (1). This is caller-derived object provenance, not yet a runtime FieldOffsets table proof.
Eleven child windows were recovered. CoreParam..ctor calls Factory.CreateCoreData (33869872), which calls Factory.FixInitSpec (33896384; 2432-byte window, pFixSpec/spec parameters) and Factory.InitCoreData (33898816; 912-byte window, coreData/spec parameters). FixInitSpec has named RNG initialization and GetRand calls, rare-color checks/correction, gender distribution and size calculation. InitCoreData calls SetPersonalRnd, SetID, SetColorRnd, SetMonsNo, SetFormNo, SetLevel, SetSeikaku, SetSex and six SetTalent functions. Static direct-call order is not proof of a single executed RNG sequence.

## V6.0 implementation
- Native metadata registration candidate scan for adjacent fieldOffsets/typeDefinitionsSizes count/pointer pairs; match all six caller-derived anchors before emitting InitialSpec field offsets and instance size candidates. Empty/ambiguous candidates are explicitly retained; no runtime registration claim.
- Bounded CFG provenance from FixInitSpec and InitCoreData entry object arguments to field reads/stores, direct calls, field comparisons and RNG return candidates; window hash revalidated from actual NSO.
- Synthetic field-offset rejection and field-to-call/result-to-store tests; replay after Capstone install in encounter CI.
- Derived JSON artifact BDSP-NativePokemonGenerator-V1-field-evidence. No native binary payload committed.
- V6.0 real CI pending. Generator semantics, sentinel normalization, exact RNG order, and guaranteed-IV position selection remain unresolved.
