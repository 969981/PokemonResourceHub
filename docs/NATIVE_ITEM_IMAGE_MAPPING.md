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
