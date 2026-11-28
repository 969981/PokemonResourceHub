# PKHeX Drawing adapter and cross-game form evidence

The adapter references pinned PKHeX.Core and Drawing.PokeSprite and takes actual PKM objects. Base-image retrieval returns a detached caller-owned Bitmap and resource provenance. Explicit native HOME selector remains required until verified semantic mapping exists. Optional stock fallback is labeled; it may be composite and obey upstream settings. Eggs and Gen3/4 normalization deliberately use stock fallback or no result. This is an opt-in library, not a patched upstream PKHeX distribution. It does not silently change stock SpriteUtil or ResourceManager.

The Windows probe builds actual V2 SQLite from the verified snapshot, validates Bitmap loading, compares SDK SpriteName port to compiled official SpriteName, and produces numeric candidate matches across 23 Personal tables. A matching number or availability is not proof of equivalent form semantics. Verified cross-game forms remain zero until evidence supports explicit canonical entries. Later game-specific selector evidence will promote reviewed matches. Preserve HOME seven-field selector and all source-specific IDs.

Modern asset pipeline: [assets/modern-games-import](https://github.com/969981/PokemonResourceHub/tree/assets/modern-games-import). Its successful packages will be separately repinned and indexed; current adapter CI uses the original 14,889-image snapshot.
