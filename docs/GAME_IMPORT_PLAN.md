# Game image integration plan V0.3

Observed source refs in [catalog/game_import_plan.json](../catalog/game_import_plan.json) are discovery snapshots, not a claim that exports are complete. Pin a verified package commit per importer. LA repository could not be confirmed. Never clone entire ROM/unpack trees in public CI; sparse-checkout only approved derived package. No redistribution of game assets from CI.

## Target coverage
| Game | First import | Further resources |
|---|---|---|
| HOME 4.1.0 | portrait, box_icon, type symbol/text, language, ball display, game version, origin | item/mark/wallpaper candidates, supplemental markings/status/medal; general item/ribbon/encounter mark IDs unresolved |
| ZA 2.0.2 | Pokemon icons/portraits if present, item, ball, type | donut, flavor power, ribbon/mark, UI, wallpaper if present |
| SV 4.0.0 | Pokemon icon, item, ball, type | tera, ribbon/mark, wallpaper, sandwich, status |
| SWSH 1.3.2 | Pokemon icon, item, ball, type | Gmax, ribbon/mark, wallpaper, curry, status |
| BDSP 1.3.0 | Pokemon icon, item, ball, type | ribbon, wallpaper, seal, status |
| LGPE 1.0.2 | Pokemon icon, item, ball, type | avatar, UI, status, any available box visuals |
| LA | Pokemon mugshot/icon, item, ball, type | alpha, research UI, effort/status, pasture images if present |

All categories are targets, not guaranteed to exist. Separate portrait/box_icon/mugshot and normal/shiny; never upscale as original portrait. Record absent, unmapped, candidate, verified and quarantine separately. HOME has 112x112 images in portrait directory: preserve file and upstream selector, but quarantine as high-resolution portrait pending source audit. No default resolver may return quarantined or candidate images as verified.

## Unified database & API
HUB-051 unify independent PKHeX/HOME databases by source-scoped origin IDs, global sha256 content identity, namespaces and migrations; preserve existing tables and source evidence, no filename join.
HUB-052 canonical species/form semantics with version/edition, native selectors, PKHeX Personal rows; explicit gender, variant, shiny and view crosswalk, conflicts retained.
HUB-053 unified queries: GetPokemonImage, GetItemImage, GetBallImage, GetTypeImage, GetLanguageImage, GetRibbonImage, GetMarkImage, GetWallpaper, GetOriginImage, GetVersionImage, GetStatusImage. Explicit source/usage/locale, fallback trace and evidence. PKHeX keys remain namespace-scoped. HOME type display, message label and PKM Type ID separate; HOME ball display and Item ID separate. Do not assume ordinary item IDs from ball texture atlas.
HUB-054 package import contract for ZA/SV/SWSH/BDSP/LGPE/LA; require manifest, hashes, source evidence, verified ID tables, coverage and reproducible output.
HUB-055 legacy GB/GBC/GBA/GC/NDS/3DS: separate generation item/type/native species numbering, sprite palettes/front/back/frames, wallpapers and ribbons where present.
HUB-056 .NET adapter: source policy, lazy cache, missing-state and fallback markers, original PKHeX compatibility. No claim of transparent injection into upstream Drawing.ResourceManager.

## Priority
P0: finish current CI; validate HOME native auxiliary maps and quarantined images; unified catalog and query contract.
P1: ZA/SV/SWSH package adapters; then BDSP/LGPE and LA once source exists. Prioritize actual verified image mappings over complete archive count. Legacy adapters can proceed independently.
