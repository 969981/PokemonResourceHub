# 开发路线图

状态：scaffold = 本次骨架；planned = 未实施；verified = 真实数据与 CI 验收完成。不得把空模块标记 verified。

| ID | 任务 | 状态 |
|---|---|---|
| HUB-001 | 仓库骨架、AGENTS、架构与资源规范 | scaffold |
| HUB-002 | 跨世代游戏注册表、版本命名空间 | scaffold |
| HUB-003 | 资源分类、manifest 合同 | scaffold |
| HUB-004 | 本地资产隔离及来源策略 | scaffold |
| HUB-005 | SQLite V1、初始化与基本测试 | scaffold |
| HUB-006 | canonical Species/Form 与原生映射 | partial: PKHeX species + form candidates |
| HUB-007 | Item/Ball/Ribbon/Mark/Type ID 映射 | partial: PKHeX namespace |
| HUB-008 | Asset、来源、证据、转换记录 | scaffold |
| HUB-009 | SHA256 内容去重、像素审计 | partial: SHA256/header |
| HUB-010 | PKHeX 导出器集成、固定上游 commit | implemented; CI pending |
| HUB-011 | PKHeX 全量文件清点及资源导入 | implemented; CI pending |
| HUB-012 | ResX alias、SpriteName 特殊规则对照 | partial; C# parity pending |
| HUB-013 | HOME manifest 导入 | planned |
| HUB-014 | HOME 原版大立绘 | planned |
| HUB-015 | HOME 原版盒子小图标 | planned |
| HUB-016 | HOME UI、属性、语言等图标 | planned |
| HUB-017 | Pokemon Resolver 精确查询/回退 | planned |
| HUB-018 | 道具/球/缎带/属性/壁纸 Resolver | planned |
| HUB-019 | .NET PKHeX adapter 及回归测试 | planned |
| HUB-020–025 | ZA/SV/SWSH/BDSP/LGPE/LA 导入 | planned |
| HUB-026–030 | 跨游戏缎带、属性、壁纸、出身/语言、覆盖率 | planned |
| HUB-031–036 | 图片对比、资源浏览器、API、分包、HOME/PKHeX 接入 | planned |
| HUB-037–038 | 3D、骨骼、动画、材质、地图 | planned |
| HUB-039 | 前代接入总任务 | planned |
| HUB-039A | GB/GBC：RGBY/GSC，原生索引及单色/色板 | planned |
| HUB-039B | GBA：RSE/FRLG，正背面及异色调色板 | planned |
| HUB-039C | GC/N64/Wii：独立衍生资源命名空间 | planned |
| HUB-039D | NDS：DPPt/HGSS/BW/B2W2，图集与帧 | planned |
| HUB-039E | 3DS：XY/ORAS/SM/USUM，原版图标与纹理 | planned |
| HUB-040 | 上游差分 CI、版本化发布 | planned |

## 验收关卡
1. 骨架：目录、注册表、schema、合成 fixture CI 通过。
2. PKHeX：完整目录、ResX 别名、未知资源、重复 hash、实际 resolver 与上游对照。
3. HOME：每张大立绘/小图标可双向追溯；报告性别/形态/异色覆盖；不将其他用途图标混入。
4. 现代游戏：按版本验收，未匹配保留未知；不以图片数量替代业务覆盖。
5. 前代：以代表性 ROM 版本的合法本地导出样本验收，验证旧世代 ID、色板、正背面及区域差异。
6. 发布：可重复构建，schema migration、包 checksum 与来源许可审计。

近期 P0：先验收骨架，再完成 HUB-010～012 与 HUB-013～019。前代的合同设计已预留，无需重新设计目录。

### Follow-up acceptance
Bootstrap 4/4 passed (ea15ab4). Full audit failed on text encoding before manifest; strict BOM decoder and compiled upstream Personal/SpriteName probe added. Real output, parity, special aliases and canonical cross-game forms remain pending verification.

## V0.3 work (PR branch)
V0.2 merge 2b04f24: 7405/7405 ResX, 7122 distinct hashes, 15689 Personal rows, 16580 form mappings, 1408896 direct SpriteName vectors, zero mismatch.
| ID | Scope | Status |
|---|---|---|
| HUB-041–043 | Special keys, gmax, egg, empty, unknown, Shadow Lugia | implemented; actual counts pending |
| HUB-044–045 | Actual Windows Drawing base image and fallback probe | partial; CI pending; Totem and overlay pixels excluded |
| HUB-046–048 | Item lumps, ribbon counts, wallpaper rules | planned |
| HUB-049 | Full decoded pixel SHA256 | planned |
| HUB-050 | Cross-game semantic forms | planned |
| HUB-013–015 | HOME pinned core selector, portrait and icon import | implemented; real CI pending |

## HOME auxiliary and cross-game integration
See [GAME_IMPORT_PLAN.md](GAME_IMPORT_PLAN.md). HUB-016 auxiliary inventory/mapping implemented pending actual CI; HUB-051–056 unified catalog, semantic crosswalk, resolver, modern/legacy adapters and SDK planned. HOME portrait dimension mismatch is quarantined and audited, not resized or hidden.

## Actual image snapshot and unified V2
HUB-057/058: 14,889 actual files committed and materialization CI passed at 3f170f7. HUB-051/053: V2 runtime catalog and exact Resolver V1 implemented on stacked branch; real snapshot CI pending. HUB-052: modern type/language bridge only; canonical cross-game Species/Form, other item/ball domains remain open. HUB-056/062: C# read-only SDK implemented, compilation/smoke pending; upstream PKHeX integration not yet implemented.

## Full catalog release gate
- HUB-065/067/068: six-source database and HOME/LGPE type style regression accepted at 7f35ad1 (28,704 files, 68,025 lookup rows, 324 additional crosswalks).
- HUB-071/072: full snapshot lock pending ZA/core and final Git commit; full workflow configured, no seven-source artifact yet.
- Release blocker: resolve NU1903 SQLite native dependency warning, then rerun SDK tests.

## Eight-source expansion
- HUB-081: seven-source snapshot CI 46105838400 passed; 63,912 paths, 32,478 hashes, 138,441 lookups.
- HUB-077: delta audit and local unique-payload staging implemented; real CI pending.
- HUB-078–080: upstream exporter contracts identified, actual exports pending.
- HUB-082–087: semantic coverage, atlas slicing, remaining resources, eight-source database and browser planned. See [expansion contract](EIGHT_SOURCE_EXPANSION.md).

- HUB-077: pinned delta CI 46106161962 passed; owner-authorized public full-path materialization and SQLite overlay implemented, publication CI pending.

- HUB-077: HOME publication CI 46106349411 passed, asset commit 1ca22bf; 10,641 HOME paths and 67,069 total indexed paths.
- HUB-079/086: eight-source overlay builder and publication gate implemented; real LA and BDSP packages required, CI pending.
- HUB-087: local read-only browser implemented with pagination, path/hash/key search and provenance detail; real database smoke pending.
- HUB-088/089: publication workflows support main and feature branches; versioned release and checksum support, other games' additional export coverage pending.

- HUB-082/085: ZA native classification and SV UI structural audit jobs added, real results pending; no SV PNG export claimed.
- HUB-083/084: SWSH raw UV crops and LGPE targeted UI texture decoding/publication jobs added; real CI pending, semantic mapping and full source coverage not claimed.

- LA/BDSP targeted export verified; actual public publication and eight-source DB pending. ZA path classification and SV UI structure audit passed; SV PNG export remains separate. PR #6 explicit real publication acceptance workflow added.

## Pokemon image coverage (PIC-001–010)
- PIC-005/006 prerequisite: SWSH zero-delta supplemental staging repaired; CI pending. Native selectors, UV coverage, and one pixel discrepancy remain open.
- PIC-001/002: normalized logical keys and independently evidenced expected-resource universe planned.
- PIC-003/004: LGPE Personal/form/gender/shiny selector research planned; 221 image records, 153 non-placeholder species candidates, no verified selector.
- PIC-005/006: SWSH CapList semantics and layout selector proof planned; 884 filename matches are candidates only.
- PIC-007/008: SV Pokemon semantic mapping and UI resource targeting planned; 2,038 source files structurally decoded.
- PIC-009/010: LA small/large icon key diff and native selector planned.

- PIC-001/002/003/005/007/009: pinned candidate evidence audit implemented, real CI pending; expected universe and native semantic selectors remain open. PIC-018: character image candidate package from existing exports, CI pending. See [coverage and character images](POKEMON_IMAGE_COVERAGE.md).

## SV targeted UI and character candidate index
Accepted run 46107841965: 4,626 Pokemon candidate records (LGPE 221, SWSH 884, SV 2,038, LA 1,483); artifact 15248461739. Character artifact 15248496845 has 392 logical candidates (ZA 85, SWSH 307, BDSP/LGPE/LA zero name hits). Not verified NPC identities. Bootstrap Python 3.10 failed on hashlib.file_digest; replaced with streaming SHA256 in affected new modules. New SV workflow replays pinned 953 archives / 24,054 structural texture records; classifies by texture name, separates archive-context review, decodes only selected member groups through upstream decoder, checks native hashes and PNG structure, writes candidate SQLite with NULL business IDs. Real targeted result and semantic identity, localization, native selector, atlas cropping and publication remain pending. No claim of complete NPC export.

## Windows SQLite connection lifecycle (PIC-008/023)
Run 46108110880 stopped at test_db_preserves_unknowns, WinError 32 on temporary CharacterResourceCandidates.sqlite. Bootstrap run 46108110429 passed Linux Python 3.10/3.13, failed Windows on the same test. sqlite3.Connection context manager commits/rolls back but does not close; wrap writer with contextlib.closing plus transactional context, wrap test reader with closing, add rename/unlink regression. No test skips or weakened constraints. Actual SV decoding had not started; new CI pending. Previous SWSH zero-delta run 46107638541 passed all five jobs, audit artifact 15247524859. Python 3.10 hash compatibility passed Linux.

## PIC-025–031 SV native namespaces and layout evidence
Accepted targeted CI 46108297836: 24,054 scanned, 865 selected/verified, 84 unique PNG, zero selected failures; artifact 15248865991. New review workflow consumes this exact run, checks hashes, generates numbered contact sheets, duplicate source groups and all 23,189 remaining records. Native inventory inspection found chara_m (52 subdirs), chara_s (90), btl_dan_icon_chara (18), and three pokedex thumbnail namespaces (400/200/243 subdirs). Counts are directories, not verified images. Exporter targets these six original namespaces and validates sources, texture identities and PNGs with upstream decoder. Layout pass inventories FLYT/FLAN headers/sections across 953 containers, records unsupported/invalid separately. Trainer trdata/trtype, UI pokeicon/ymap/pokedex, character sav_tr/sav_uq and localization candidates are inventory-only. Native table decoding, material-to-pane binding, true NPC ID/name linkage, second-pass semantic selection and UV cropping remain open; no synthetic image generation or verified identity claim. CI pending.

## SV native trainer identity research (PIC-029/030)
Accepted CI 46108746261: 1,003 image records / 991 unique PNGs, 160 character image records (52 medium/90 small/18 battle), 843 Pokedex thumbnails, 29,127 layout/animation structures, 305 identity sources, zero export failures. Review artifact 15248687009: 84 contact sheet images, 865 aliases, 23,189 remaining (20,313 unclassified/2,876 context review). Native artifact 15249035931. New workflow uses pinned native BFBS + BIN pairs trdata, trtype, trenv, yamp_npc_navigation_data, 4 native message tables across 10 language directories, exact token/label references, full field inventory and SQLite with unresolved character_id NULL. Native binary reads are performed in CI because connector exposes UTF-8 only. No verified character identity or guessed join; real data CI pending. Material/pane/UV semantics remain open.


## Image business mapping V1
- HUB-090: readable names and source-scoped Pokemon/item export implemented; real CI pending.
- HUB-091: native item selectors, localization and canonical cross-game form mapping pending.

- HUB-098–100: native table joins and named PNG export implemented; real original-data CI pending.

## PIC-036–040 trainer identity acceptance and map icon binding
Run 46109509811 passed: four native tables, forty localization tables, 8,390 text rows, 349 field shapes, 822 exact message references, zero exact character image references. Downloaded and inspected actual artifacts 15249061425 and 15249035931. trdata values=756, trtype=146, trenv=167, navigation=3. trdata.trainerType joins trtype.nameLabel uniquely for 742 records, 3 ambiguous (duplicate identical su2_bukatu_clavel), 11 unmatched (8 empty, 3 youthm). Duplicate trid values preserved by source ordinal. trdata.trNameLabel matches 680 labels, trtype.msgLabel matches 142. Empty/control text retained. 76 cameraObjectName records contain 36 distinct trNNNN_NN tokens, all match sav_tr/sav_uq resource directory; these are camera references, not verified model selection. 160 character image rows / 148 unique PNGs; chara_m/s tokens do not directly match trainer tables. Added map icon/destination BFBS audit of seven tables and deterministic join report; image mapping remains unresolved pending actual evidence. PR #6 was already merged and branch removed, created fresh research branch from main 0d3fc18.
