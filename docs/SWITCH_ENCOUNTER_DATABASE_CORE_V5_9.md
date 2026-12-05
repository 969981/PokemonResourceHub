# Switch EncounterDatabaseCore V5.9 — InitialSpec and CoreParam native generation graph

## Accepted V5.8
Run 46606659773 / job 142501055671 passed. CreateSimpleParty RVA 46377280, 368-byte bounded window. All 24 caller parameter checks passed.
Observed direct calls in CreateSimpleParty: InitialSpec..ctor at site 46377460 -> 33890768; PokemonParam..ctor(spec) at 46377516 and 46377592 -> 33902912; PokeParty.AddMember at 46377532 and 46377608 -> 33906592.
PokemonParam constructor (192-byte window) calls CoreParam..ctor at 33903012 -> 33869664, Accessor.GetPersonalRnd at 33903024 -> 38422640, Factory.CreateCalcData at 33903028 -> 33899728, Accessor.AttachEncodedData at 33903068 -> 38420656.
InitialSpec is constructed before PokemonParam in the caller, not a direct call from InitialSpec to PokemonParam.
Entry stack read sites: talentVNum 46377380, form0 46377384, form1 46377540, seikaku1 46377552. No native sentinel normalization or IV generation algorithm proven yet.

## V5.9 changes
- Candidate allocator return tagging for target 2817104, tracking callee-saved object references and argument-origin field stores by byte width and offset. Allocator type/alias proof remains incomplete.
- Recover and validate IL2CPP metadata field ownership and names for InitialSpec, PokemonParam, CoreParam; metadata ordinal is not runtime offset.
- Pin three generation constructor RVAs and expand named direct call graph to depth 3 (maximum 64 child windows); preserve aliases, unknown targets and incomplete function boundaries.
- Add synthetic allocation/store provenance regression.
- Reuse existing generator evidence CI. Real V5.9 acceptance pending; no original game payload committed.

## Next gates
Associate object allocation candidates with actual InitialSpec field offsets; prove field consumption in CoreParam/Factory, RNG calls and generation ordering. BDSP-181, 155C, 157 and SW-002 remain open.
