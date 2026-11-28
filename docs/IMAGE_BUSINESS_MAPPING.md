# Image Business Mapping V1

Non-destructive CSV, JSONL and SQLite index for Pokemon and item images.
Optional named copies are generated outside image-assets; original paths stay intact.

| Domain | Identity | Status |
|---|---|---|
| HOME portrait / box icon | seven-value native selector + usage | verified native selector, quarantine excluded |
| PKHeX item | ModernItemIndex + drawing variant | verified business ID, en/zh-Hans/zh-Hant/ja from pinned PKHeX |
| HOME ball item | HOME.BallItemID | verified native selector, not assumed PKHeX |
| PKHeX Pokemon | ResX key | distinct classic/artwork/circular resource keys |
| LA, LGPE, SWSH, SV, ZA, BDSP | native names / existing candidates / archive paths | candidate or unresolved |
| Exact SHA256 match with PKHeX item | same bytes | candidate only |

Usage is not inferred from resolution. LA large icon is not declared a portrait.
Rows preserve original path, revision, source metadata, evidence, dimensions,
SHA256 and status. A stable identity suffix prevents name collisions.
No cross-game semantic mapping is guessed from filename or hash.

Run:
    python -m resourcehub.mapping.image_business --db build/catalog.sqlite --out build/image-mappings

Optional --item-names points to pinned PKHeX item text.
Optional --assets image-assets verifies bytes and materializes named copies.
CI builds from actual main image snapshot and uploads indexes and coverage
summary; does not duplicate or rename PNGs in Git. Native selector and
localization research is still needed for non-PKHeX item identities.
