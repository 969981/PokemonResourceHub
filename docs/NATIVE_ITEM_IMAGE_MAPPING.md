# Native item image mapping V1

ZA original world/exl/item_data/item_data/item_data.bin: schema slots Id=0,
InternalName=2, IconName=3; join exact native icon path to source blob and
texture PNG. SV original itemdata_array.bin: slots Id=0 and IconName=2;
zero-padding is separately reported as candidate. SWSH original item.dat:
ID indirection at 0x44, physical records 0x30, sprite u16 at +0x1A; require
agreement with existing STATIC_TABLE_MATCH links. All three table inputs
are pinned to original Git blob IDs. Static table matches are not runtime
selector proof or cross-game PKHeX ID equivalence. Shared images and ambiguous
textures retain all mappings. Only exact static links generate named PNGs;
ZA InternalName is internal text, not localization. CSV, JSONL, SQLite and
manifest accompany copies, original image-assets is unchanged. CI acceptance,
native localized names, zero-pad/runtime proof and unified SDK are pending.

## V1 acceptance (run 46110740963)

ZA: 535 static IDs / 535 records, 375 distinct source PNG paths.
SV: 827 static IDs / 1148 records, 259 paths, 307 padding candidates, 14 unresolved.
SWSH: 964 static IDs / 1608 records, 477 paths, 644 placeholders.
Artifact 15249925199 contains 2330 files. No runtime claims.

## V1.1 localization

Native DAT/TBL decoded JSON for ZA and SWSH, verified native name CSV for SV,
all at the existing pinned upstream commits. Join message ordinal to label,
then numeric ITEMNAME label suffix to game-local ID, not ordinal to ID.
Status static_label_match is a label-level relationship, not runtime proof.
Export native-item-names CSV/JSONL, per-language coverage manifest, and a
native_item_name table and native_item_image_localized view in the separate
native-items.sqlite. Four priority languages required; additional available
languages included. No changes to the existing unified catalog or image-assets.
SV padding candidates remain non-publishable until native selector evidence.
