# NineSourceCatalog V2 — Pokopia 2.0.1

The immutable eight-source release eight-source-catalog-ec01b73a58d0 is the input; its SQLite file is copied, never changed. The V2 user_version and old resolver/API remain unchanged. The separate nine-source artifact is produced only after image publication succeeds, and is not a new public release.

Native entity/name tables contain 4,600 item slots (including zero and empty names), 128 reaction slots, 61 skill slots; nine locales; item native name index and raw fields, including unproven category/stack fields, are retained. The 2,738 source text tables include 195 structural nine-language groups and 983 unlinked tables; all JSONL forms, source entry, offsets, raw metadata and locale evidence are retained. M8 role assignments are explicit. Unknown language/semantic assignments remain unknown.

Pokopia image paths are verified against the published SHA256 manifest. Pokopia.ItemID uses explicit primary/extra272/extra14 variants; candidate opt-in is required. Villager portraits use reference_sprite_id, not a claimed native villager ID; no texture-number to species inference. Source data from the pinned upstream is used directly rather than copying third-party icons.

Use PokopiaCatalog.GetItem/GetSkill/GetReaction, GetItemImage, GetNativeImage, GetVillagerPortraitCandidates, GetReferenceCandidates, and GetTextForms. Old ResourceCatalog methods stay compatible. The actual counts, asset revision and baseline release are recorded in the build manifest. Final acceptance requires successful full build and SDK probe. Redistribution rights for Pokopia were not independently inspected.
