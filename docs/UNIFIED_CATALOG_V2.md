# PokemonResourceDatabase V2 / Resolver V1

Asset snapshot fixed at [3f170f7a121491084796a845cbc62a21c9d32724](https://github.com/969981/PokemonResourceHub/commit/3f170f7a121491084796a845cbc62a21c9d32724). Materialization run 46103199000 succeeded; 7405 PKHeX + 7484 HOME files. Code is developed on a stacked branch while PR #2 Drawing CI remains open.

V2 is a new generated runtime index, not an in-place upgrade of V1. Original PKHeX Personal and localization tables remain in V1 outputs; later semantic schema will integrate them. V2 indexes actual paths, globally deduplicates content SHA256 while retaining all source files, and scopes lookup by source, namespace, kind, key, variant. No guessing canonical forms. Every actual file is rehashed before build; extra/missing files fail. Quarantined images are excluded at runtime, even when a selector exists. No automatic cross-game fallback.

Reviewed bridge: 18 modern MoveType values verified against HOME native type names and 10 LanguageID values against HOME raw language tags; no Gen1/2 type-number equivalence. Other HOME native IDs stay in HOME namespaces. Direct PKHeX ResX keys remain exact; PKHeX inferred wallpaper/type aliases require explicit candidate opt-in. Pokemon resolver reuses validated SpriteName key generation; optional fallback returns trace and does not compose actual overlays. Full Drawing parity still separate. SDK supports direct PKHeX ResX and business-ID lookup for modern items, balls, ribbons/marks and HOME modern types/languages; native HOME Pokemon selector can be queried. No automatic injection into upstream PKHeX. The SDK also ports direct SpriteName key generation for Species/Form/Gender/Context/Shiny; smoke cases are tested, but this new C# port still needs independent full parity against upstream. Full SpriteBuilder normalization/composition is not implemented.

## Local use
Checkout pinned asset commit separately:
```sh
git clone https://github.com/969981/PokemonResourceHub.git snapshot
git -C snapshot checkout --detach 3f170f7a121491084796a845cbc62a21c9d32724
python -m resourcehub build-unified --snapshot snapshot --out build/pokemon_resources_v2.sqlite
python -m resourcehub resolve-pokemon --db build/pokemon_resources_v2.sqlite --assets snapshot/image-assets --species 25
python -m resourcehub resolve --db build/pokemon_resources_v2.sqlite --assets snapshot/image-assets --source HOME --namespace MoveType --kind type --id 9 --variant JPN:symbol
python -m resourcehub resolve --db build/pokemon_resources_v2.sqlite --assets snapshot/image-assets --source HOME --namespace LanguageID --kind language --id 9
```

C# reference sdk/dotnet/PokemonResourceHub/PokemonResourceHub.csproj:
```csharp
var hub = new PokemonResourceHub.ResourceCatalog(dbPath, assetRoot);
var item = hub.GetItemImage(50);
var ball = hub.GetBallImage(4);
var type = hub.GetHomeTypeImage(9);
var language = hub.GetHomeLanguageImage(9);
var sprite = hub.GetPokemonImage(25); // direct SpriteName resource-key contract
var homeBall = hub.GetHomeBallImage(4); // HOME native display domain
```

Next: canonical Species/Form crosswalk, ball semantic mapping, Personal and localization integration, per-game import adapters, typed wallpaper/tera/origin queries, direct PKHeX Drawing adapter, decoded pixel hashes and complete visual parity. No claim that current SDK modifies stock PKHeX.
