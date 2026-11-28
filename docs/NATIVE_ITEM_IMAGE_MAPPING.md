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

## V1.2: SV localization correction and candidate review

V1.1 runs 46111139692 and 46111145798 failed with required language missing SV ja.
Read per-language decoded messages and label CSV pairs from pinned SV upstream
instead of the aggregate names CSV; verify ordinal, label and hash64 equality.
Required zh-Hans, zh-Hant, ja and en remain mandatory. New tests cover mismatches.

SV candidate review outputs sv-item-review.csv, sv-item-review.jsonl and
sv-item-review-manifest.json. It enumerates numerical icon-token alternatives
(not Item ID equality), verifies candidate PNG hashes, and lists exact static
Item IDs sharing each native path. No candidate is promoted by this audit.
Upstream sv-native-image-selector-audit.md identifies 02112F54 and the
+0x1B30/+0x1B70 receivers as the ItemData research entry points; 014A6CFC and
014A6DF4 are box pane formatters and not item selector evidence.

NineSourceCatalog is present on main but absent from this feature branch.
Do not merge or publish until V1.2 acceptance; integration must use the current
nine-source catalog baseline, keep PKHeX ID namespaces separate, and validate
source/version/path/hash joins. Retain existing catalog files and query contracts.

## V1.2 acceptance / V1.3 native selector investigation

All eight distinct PR CI workflows passed at ec5a0ac. Native run 46111684883,
artifact 15250155306 (26,340,318 bytes, SHA256 647c45bcc4523fa81d984df14bafe6555905e39c26379f2b83e23f6d68f0c2ce)
was downloaded and independently inspected. 321 review rows: 307 single-path
zero-pad candidates (302 distinct paths), 14 no candidates, zero ambiguous.
All 307 have three-digit tokens and matching four-digit BNTX texture names.
Item 1230 item_332 shares item_0332 with 77 exact-match IDs; no promotion.
Unresolved IDs 1837–1841 and 1947–1955 all use item_dummy and lack nonempty
name matches in all imported locales. This is a dummy-name observation,
not proof of invalid items or native fallback behavior. 35 SV IDs lack names.
Names: ZA 535 x 11, SV 1113 x 10, SWSH 964 x 10 = 26655 records.

SV upstream run 46107144571, focus artifacts 15248038099/15248207169:
both builds show BL 00a2c28c -> 02112f54 and BL at 02112fb4,
02112fdc, 02113034, 0211305c -> 00dc5c18. Read pinned dual C exports:
02112f54 calls generic resource loader for owner +1a98,+1b30,+1ad8,+1b70;
00dc5c18 stores subobject fields +8,+18,+20,+30. The ItemData bin anchor
03bd55c1 is independently backed by earlier ELF string and ADRP+ADD evidence.
BFBS literal loads through +1b70. No IconName selector proof yet.

New sv_item_selector_audit.py scans both SHA-pinned ELFs and C inventories
for receiver offsets, branch targets, raw immediate candidates, expanded
item strings/xrefs, loader string anchors and dummy path names in the Git tree.
Outputs short evidence excerpts only. Receiver identity and function boundaries
are candidates; no automatic promotion. New dual-build workflow pending CI.

## V1.3 original ItemData field evidence

Direct read of pinned SV itemdata_array.bin (84892 bytes; Git blob c5029fbeebad8c06d4034d07fb0a52df09cdaf65) and schema ItemDataArray.fbs confirms 1148 records. Item 328 (TM001) has IconName item_0332 and Item 1230 (TM00) has item_332. Both have ItemType=7, ItemGroup=4, FieldPocket=5, FieldFunctionType=2, SlotMaxNum=999; Price=1600/10000 respectively. Native item_0332.bntx exists, size 45160, Git blob 5aaa333cf76dbb4b3ee4e05dc936775ae33a4586. Exact item_332 directory query returned 404. These are static corroborations, not runtime padding proof.

All 14 item_dummy records have absent Price and SlotMaxNum=999. IDs 1837–1841 have ItemType=9 (EVENT), FieldPocket=8 (EVENT), SortNum=255. IDs 1947–1955 have ItemType=3 (NORMAL), FieldPocket=7 (PICNIC), SortNum=60–68. Their nonempty localized names are absent in V1.2. Adjacent IDs 1836, 1842, 1946 and 1956 have distinct non-dummy icons. Reserved/unused status and rendering fallback remain unproven. Do not mark these records as invalid or assign substitute icons.

sv_item_business_audit.py exports all native business fields with explicit presence flags, image statuses and localized names to sv-item-business-fields.jsonl and sv-item-business-summary.json. New CI will verify table blob and mapping record offsets. No promotion, no main changes. The original selector CI 46113702270 remains independent.

## Dual ELF selector audit acceptance: run 46113702270

Both jobs passed. Downloaded artifacts 15250088206 (Scarlet) and 15250563592 (Violet): 97871/97873 C functions, 92 receiver candidates, 159 direct branches, 44 raw field immediates, 54 item strings, 63 string xrefs, no dummy-name Git paths. All seven JSONL row sequences agree across builds after excluding C file SHA256 headers. No selector promotion. Loader strings at 03bd55c1, 03ca751d, 03c78377 identify itemdata BIN and battle_item_conversion BIN/BFBS. The remaining ItemData BFBS literal appears directly in 02112f54.

Read Violet C at 00a2bd98, 019215e0, 00fb9e50, 00fb4dd0, 01831094, 01831190. Startup associates globals 047d8900/08/10 with both 02112f54 and 019215e0; the latter polls four resource handles, calls 00fb9e50 with owner+1b30/+1b70, then 00fb4dd0 and stores its three pointers at owner+1b18/+1b20/+1b28. 00fb9e50 derives the BIN root from the first u32, BFBS root from the first u32 of schema buffer, and a relative pointer through BFBS vtable slot 4; exact schema-object semantics require BFBS schema verification. 00fb4dd0 copies the three pointers conditionally. 008cbc9c is a char-array false-positive, not a qword-scaled ItemData member. 0167fda8 is a raw offset getter without proven receiver identity. Extended scanner tracks parsed pointers and global candidates, still no runtime selector evidence. New CI pending.

## ItemData lookup and BFBS reflection evidence

Run 46113988278 passed both builds; artifacts 15251052787/15250919337 downloaded and compared. All nine JSONL record sequences agree excluding c_sha256. Each has 128 receiver candidates, 264 direct branches, 58 field immediates, 8 parsed-pointer consumers and 4 Owner-global candidates. V1.3 build 46113988285 passed; latest e20e40b all nine distinct workflows passed.

Read both original Ghidra exports of 01830f6c: allocation 0x1bb0 with alignment 8, calls 01831094; 01830ec4 stores allocation via 018312bc into global 047d8908. 02113b0c clears it through the same replacement function. Raw BL 00a2c258 -> 01830ec4 and 00a2c2e0 -> 019215e0 corroborate startup. The global storage is an owning pointer rather than inline item table.

018dc090 uses param_2+1b18, reflection vector name values, iterates ordinal, calls 00e90ee0 to obtain record access object, searches reflection field vector via bsearch using DAT_03c19e97 and compares integer to param_3 & 0xffff. No binary search on item IDs was observed. The exact field string at that address is pending raw ELF check. Four C-corroborated incoming BLs: 0211340c, 02113580, 021136f8, 01a566f0. Two other BLs are nearest-entry-only, not attributed to enclosing C functions. 021133fc and 02113570 check ItemGroup==6/8; 021136e4 reads WorkPpUp/WorkPpSelTgt/WorkPpRcv; 01a566bc dispatches integer fields including Id/Price/BP. The IconName getter itself is not recovered.

Directly parsed native BFBS blob 156a3bba92e430700738cf7e4d2e58463bdf16a9 (125376 bytes): root object ItemDataArray, native vector field values id=0 vtable offset=4 type Vector(Object). ItemData Id id=0 offset=4 Int; IconName id=2 offset=8 String; Price id=3 offset=10 Int; ItemGroup id=14 offset=32 Int. pkNX reference names Table vs native values, same slot. The binary was read via GitHub and parsed independently, not inferred from reference FBS.

Extended selector audit includes lookup/caller focus and exact NUL-terminated field-token search including pooled suffixes, plus raw anchor 03c19e97. Exports item-id-lookup-callers.jsonl, item-id-lookup-consumers.jsonl, exact-field-string-candidates.jsonl, exact-field-string-xrefs.jsonl. Adjacent ADRP+ADD/ADR references only; absent hits do not prove no getter. Candidate statuses unchanged; no runtime claims or publication.

## ItemData lookup return view and string getter audit

Run 46115162876 passed both builds. Artifacts 15250124802 and 15251356605 downloaded, all 13 JSONL sequences identical after excluding c_sha256. Each contains 166 receiver candidates, 381 branches, 58 raw field candidates, 6 ID lookup BLs (4 C-corroborated), 136 exact string candidates (128 Id, 7 values, 1 ItemGroup), 98 exact xrefs. Native anchor 03c19e97 resolves to Id, confirming the linear ItemData Id lookup. No independent NUL-terminated IconName/item_dummy/item_%04d/item_%03d matches in the scanned non-executable segments; this does not exclude indirect, encoded, other module or external table references.

Read 00e90ee0 and 00efa07c original C. The first resolves field name via BFBS bsearch, validates vector type 14 and element-size table, checks ordinal bounds, follows vector relative element pointer, resolves schema object by Type.index into Schema.objects, returns three qwords (data, schema object, schema root); zeroes all on failure. The second returns vector pointer. 018dc090 traverses values and compares reflected Id to low16 input. 01a566bc dispatches numeric and boolean fields, not the IconName getter. Unknown BL sites 018dbc3c/019f8358 lack trustworthy containing C boundary.

New sv_item_reflection_audit.py scans pinned dual ELF/C for BFBS String type 13 comparisons in reflection context, lookup direct/two-hop caller graph, and raw +/-0x60-byte instruction windows around both unknown BLs. Outputs reflection-string-candidates.jsonl, lookup-consumer-callgraph.jsonl, unattributed-lookup-call-windows.jsonl and summary. These are candidate evidence, not dataflow proof; no image mapping promotions, no SDK integration or publication. New workflow and regression tests submitted, pending CI.

## Reflection String and raw caller recovery

Run 46117511662 passed both builds. Reflection artifacts 15252487170 and 15252771191 downloaded; SHA256 independently matched Actions. Each has 18 candidate functions, two String reflection candidates, four direct C callers, one second-hop caller, seven graph edges and 98 instruction records. No direct overlap between known ItemData callers and the two String getters.

Read pinned Scarlet C exports 00cee868 and 0260d06c. Both perform BFBS field-name bsearch and validate BaseType String=13. 00cee868 follows actual data vtable slot and relative string offset, returns FNV-1a 64 hash, char pointer, strlen and auxiliary pointer (zero on success). 0260d06c copies string into std::string with short-string threshold 23. These are generic getters, not yet proven IconName consumers. 

Disassembled actual raw windows using AArch64 LLVM objdump. 018dbbec RET precedes 018dbbf0 LDRH and branch to 018dbbf8, which has its own stack prologue, reads global Owner 047d8908 and calls 018dc090 at 018dbc3c with hidden output pointer x8. Afterwards loads schema from [sp+8], clears output, prepares BFBS field search using ADRP/ADD at 018dbc80/84 -> 03c2f372. Exact field content pending raw ELF verification. At 019f8348 another stack prologue leads to BL 019f8358 -> 018dc090; schema read and ADRP/ADD 019f838c/90 -> 03c7edf8. Prior selector artifact 15252531784 exact string record confirms ItemGroup at this address. BL at 019f83ac -> 0353e660 receives field-search arguments. Not enough evidence for full caller identity or return semantics, no IconName attribution.

New sv_item_unknown_caller_audit.py checks both raw ADRP/ADD pairs, resolves original ELF strings, expands instruction windows and finds direct B/BL xrefs to wrappers and both String getters. Outputs unknown-caller-field-anchors.jsonl, expanded-caller-windows.jsonl, expanded-caller-string-refs.jsonl, string-getter-and-wrapper-xrefs.jsonl and summary. New CI pending; no candidate promotion, no main merge.

## Unknown caller acceptance and String callsite attribution

Latest 433b4ff: all nine distinct PR workflows passed. Run 46120217282 generated Scarlet/Violet unknown-caller artifacts 15253447260 and 15253860514. Both ZIP SHA256 match Actions, all four JSONL files byte-identical. 436 raw instruction records, four nearby field strings and 52 direct branch records. 03c2f372 = WorkFriendly1; additional anchors 018dbd8c -> 03be32c7 WorkFriendly2, 018dbe98 -> 03c0bd29 WorkFriendly3. 019f838c -> 03c7edf8 ItemGroup. These wrappers consume friendship and group fields, not IconName; complete return semantics still not proven. 00cee868 has 48 BL + 1 B, 0260d06c one BL at 0260ce88. Wrappers each have one direct B. No direct B/BL to 018dbbf0. This does not exclude indirect dispatch.

New sv_item_string_callsite_audit.py validates all 50 String getter call targets against pinned ELF and previous report, attributes nearest C entry only as a candidate with explicit call-line corroboration, records bounded raw windows and nearby string addresses, and reports co-occurrence of ItemData lookup or Catalog path-builder calls. Nearby strings are not proven arguments; same-function calls are not proven data flow. Outputs string-getter-callsite-attribution.jsonl, string-getter-callsite-windows.jsonl, string-getter-nearby-fields.jsonl, summary.json. New dual-build CI pending. No mapping promotion or main merge.

## Complete icon namespace and dummy-equivalence audit

Run 46121466835 passed both builds. Artifacts 15253908070 and 15253828276 downloaded, ZIP SHA256 verified. Both summaries: 50 String getter sites, 41 C-corroborated, 29 nearest entries, 3050 raw words, 86 nearby string records, zero same-function ItemData lookup or selected Catalog builder calls. Read 01f9d098, 01b9609c, 00cee2cc: descriptor length 3 and FNV-1a64 27366b26c0d28d33 match Tag, not IconName. 00fb50b4 builds Path%d field descriptors at runtime and hashes returned values into a map, demonstrating that literal field scanning is incomplete. This does not establish an ItemData/texture path link. 01159bb0 concatenates prefix and relative string; 01156fb0 replaces a resource reference via a string lookup. No demonstrated relationship to ItemData.

Direct Git tree 33405d3964d39f49cf919f631073473451e82598 at pinned SV source has 2558 BNTX files, all four-digit, contiguous 0000–2557; 1389 files of 8296 bytes, 1169 files of 45160 bytes. All distinct Git blobs. No item_dummy or three-digit path. Direct sample BRTI headers show 64x64 vs 160x160 respectively, BC7 format code 0x2001. Downloaded item_0000 and all fourteen ID-numbered dummy BNTX files (1837–1841,1947–1955): each 8296 bytes, 64x64, data region [4096,8192) identical to item_0000; entire file differs only 3–5 bytes at offsets 447–450/480. This is original texture equivalence, not proof that runtime uses item_0000 or the ID-numbered file. No arbitrary replacement. Directly read bag view and common bag/shop view resources (TRUIV), plus HUD itemget view; no confirmed Item ID to texture mapping. Further UI archive/layout inspection can be separate.

New sv_item_icon_namespace_audit.py and workflow validate pinned tree/table, every BNTX Git blob, fixed BRTI header layout, raw region digest groups, exact vs normalized token joins and equivalent dummy files. Exports native-icon-inventory.jsonl, native-icon-name-joins.jsonl, dummy-equivalent-textures.jsonl and summary. Full 2558-file byte audit pending CI. Formal mapping statuses remain 827 static, 307 candidate_zero_pad, 14 unresolved by literal IconName. New dummy equivalent tier is evidence only; no runtime_verified, no published promotion. Recommend integrating separate candidate evidence into unified catalog after full audit, with explicit opt-in fallback rather than blocking confirmed mappings on runtime proof.

## HUB-108 additive NineSourceCatalog integration V1

CI 46123076275 passed; ZIP 15255160027 SHA256 afbc3393fcdb764a1c63c0dc51ea8c92e7b632e27c548b7c853d6b282a22b010 independently verified. Actual summary: 2558 BNTX files, 1389 64x64, 1169 160x160, 523 raw-region digest groups, 827 exact joins, 307 zero-pad candidates, 14 equivalent placeholders. Runtime not verified. Nine-source input artifact 15253174308 from main run 46121772637 downloaded and ZIP SHA256 d2364e716d593def53c085e881a6a1b8e5a472f0d6298a419161f36e0777ce84 verified. Database SHA256 ec267a983dc4a05971aa44e66d23722856026dc607e3c46b13b6df4a7056af6a, 81628 existing paths, 9 sources, Pokopia 7525. Native V1.3 artifact 15254521528 (run 46123076227) inspected: 3291 unique game/id records, 26655 names; all 2633 rows with PNG paths match existing database by source, relative path and SHA256. SV dummy PNG resolution must independently validate pinned package evidence, raw BNTX equivalence and PNG SHA256 against item_0000 in CI. No original asset_file mutation.

New native_item_extension.py is additive against the pinned database, copies to a separate output, preserves all nine sources and existing lookups, imports native_item, native_item_name and native_item_image_evidence. Uses source-qualified ZA/SV/SWSH.NativeItemID lookup namespaces separate from PKHeX. Expected 2326 static, 307 zero-pad opt-in, 14 equivalent placeholder opt-in, 644 unmapped SWSH placeholders; 2647 added image lookups if all acceptance checks pass. All runtime_verified false. Verifies exact input digests, foreign keys and integrity. New SDK methods GetNativeItem, GetNativeItemImage, GetNativeItemName, SearchNativeItems and GetNativeItemMappings. Existing API unchanged; native methods require extended catalog. NativeItemCatalogProbe verifies language names and source-specific image behavior (including shared TM 328/1230, dummy 1837, SWSH 0). New workflow downloads exact prior runs and uses main asset snapshot 9eb7992bb575585badc69ce3c738e84fdcfa02cb, read-only token, candidate artifact only. Full integration and SDK probe pending CI. Branch has not been merged, and main nine-source generator not yet changed. Hard-pinned artifact inputs expire; replace with reproducible release inputs or rebuild on main before permanent publishing.

## HUB-109 standard export and existing lookup reconciliation

Run 46123508012 failed at Build additive catalog after successful download of all three pinned inputs and asset checkout. SQLite UNIQUE violation on resource_lookup. Independent local inspection of actual base SQLite found 964 existing SWSH.NativeItemID candidate mappings; all 964 exactly match new SWSH static table evidence by ID, sprite, asset ID, PNG path and SHA256. No conflicting paths or hashes. The base has 157776 resource_lookup rows. Migration now requires a single matching SWSH legacy candidate with STATIC_TABLE_MATCH metadata, preserves original lookup ID/file and nests prior metadata/evidence/status, upgrades grade to verified_crosswalk. Other unexpected conflicts fail. Expected reused=964, inserted=1683, native image relationships=2647, overall lookup rows=159459. No asset mutations. The earlier +2647 expectation referred to native mappings, not net new rows. Independently verified all 2326 existing materialized PNG files in V1.3 ZIP for hash and IHDR dimensions, and all 2633 non-null native paths against the base catalog. Master Ball zh-Hans/ja/en match in three source name tables.

Added native_item_export.py: deterministic Item ID filenames per source/version, items/icon for 2326 static mappings, candidates/zero-pad for 307 candidate mappings, candidates/placeholder for 14 equivalent placeholders, 644 unmapped rows remain in metadata only. Export reads accepted extension in read-only mode, checks full inventory, lookup grade, source hash, IHDR dimensions, output hash, preserves full evidence and multilingual JSONL, CSV/JSONL image manifest and SHA256SUMS. Atomic staged output. Integration workflow runs export only after actual SDK acceptance and uploads separate candidate package. Both new migration and export require fresh CI; no formal release or main merge performed. Long-term workflow still requires replacing expiring inputs with durable rebuild/release inputs.

## HUB-109 release acceptance and Pokopia V5 rebase of inputs

CI 46123883229 (f0477b1) passed database, real .NET SDK probe and export. Independently downloaded artifacts 15254419161 (ZIP sha256 0e7f9cab89094fb451e9fea494e081ab84a6810656d83f7e2a5dd00b7d5d2932) and 15254668300 (ZIP sha256 49af6fbd2cc5af772a21e2ecd2ca7c98fdd8011a6863afe93d989bea713aa4c2). All 2652 image package checksums and both DB package checksums pass; all 2647 PNG hashes, sizes and IHDR dimensions pass, 1333 distinct PNG hashes. SQLite sha256 6c03663231e0182d270536f57e18d9ddb28c9c77d00f1a68baaab4ad6d5664b3, 550293504 bytes, integrity_check ok, foreign_key_check zero. 81628 asset paths, 159459 lookups, 3291 native_item, 26655 native_item_name, 3291 evidence rows, runtime_verified count 0. Latest 2ecd9d1 had 12 distinct passing workflows.

Before publication, compared current main c78a0d88d3897ea47a896a3c946dea8efb30a6f6 to feature branch: diverged, 12 main-only commits. Main nine-source run 46123476778 passed, including Pokopia V5. Artifact 15255166310 ZIP digest 209755e27e208759ce4043d2b20690397d5a5b3322546fab895b6b6219fb2379 independently checked. Its database sha256 from checksum manifest is 595c319ae278cbccb9fe21a7226a1b4efe18d7353e0a07db48c98ee1d2a4c424; actual 81628 asset files and 157776 lookups including 964 legacy SWSH candidates. V5 adds 441 native_variant_locale aliases and locale evidence (9 unresolved). Do not publish older accepted V4-based database as latest. Updated base pin and snapshot to V5; added exact bidirectional EXCEPT checks for every pokopia_* table, durable rebuild input bundle, and explicit workflow_dispatch publish boolean, restricted to main and gated on successful integration. Release tag native-item-catalog-v1-pokopia-v5; refuses overwrite. Release includes database ZIP, standardized images ZIP, rebuild inputs ZIP and SHA256SUMS. For offline rebuild extract inputs, checkout asset snapshot recorded in PROVENANCE.txt, run native_item_extension with base/native/namespace directories then native_item_export; code at release tag. New V5 CI pending, publication has not yet occurred. No main merge in this round; verify updated integration before merging and manually dispatch publish on main.
