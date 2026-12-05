# EncounterDatabaseCore V2.0

本轮建立可执行的 SQLite/JSON/CSV 数据库基础。Schema user_version=1，数据库模块版本 V2.0。仅接入 LGPE 原版六类野生表、定点/赠送/交换，以及 LGPE/BDSP 六份固定 PKHeX 参考 PKL；BDSP Unity 原版、其他世代和独立原版 PKL 生成未实现。

## 数据表及中文字段说明
| 表 | 关键字段 | 含义 |
|---|---|---|
| source | game, edition, layer | 游戏、版本、原版/参考/映射证据层 |
| source | repository, revision, path, git_blob, bytes, sha256 | 仓库、固定提交、路径、Git Blob、字节数、SHA256 |
| area | source_id, source_index | 来源与原始区域索引 |
| area | native_zone_hex, native_zone_label, native_area, native_description | 原版64位地图哈希（16进制文本）、地图标签、地图组、描述 |
| area | location_candidate, reference_location, mapping_status | 地点名称候选、参考地点、验证状态；不混用 |
| area | zone_evidence_id, debug_evidence_id, text_evidence_id | 原版哈希表、调试表、PKHeX 文本表来源外键 |
| area | raw_json | 原版标量或参考区域头的保留字段 |
| encounter_group | area_id, method | 区域与遭遇类型 |
| encounter_group | native_spawn_allowed, native_spawn_count_max, native_spawn_duration | 原版生成开关、数量、时长 |
| encounter_group | native_encounter_rate, native_level_min, native_level_max, native_probability_total | 原版遭遇率、等级区间、声明概率总和 |
| encounter_group | reference_slot_type, reference_reserved, crossover_to1, crossover_to2 | 参考类型、保留字节、跨区目标 |
| slot | group_id, source_index | 遭遇组与原始Slot索引 |
| slot | native_species, native_form, reference_species, reference_form | 原版与参考物种/形态分列；LGPE参考形态由读者约定为0 |
| slot | level_min, level_max, probability | 等级区间、原版概率权重（参考为空） |
| slot | crossover_flags, reserved_bit10, evidence_status | 参考跨区标志、BDSP保留位、证据状态 |
| event | source_id, source_index, kind, native_species, native_form, level | 来源、记录索引、定点/赠送/交换、物种形态等级 |
| event | event_hash_hex, properties_json, raw_hex, evidence_status | 原版事件哈希、完整属性、原始记录字节、证据状态 |
| reference_location_slots | location, slot_id, crossover_bit | 参考主地点及跨区展开视图（非原版运行时事实） |

每张表 id 为 SQLite 主键；NULL 表示未知或不适用，不能解释成0。CSV 空值编码为反斜杠 N，字符串以反斜杠开头则增加一个反斜杠；UTF-8 BOM。JSON 保持数值/null 类型；原版超 JS 安全整数范围的属性在嵌套 JSON 文本内以十进制字符串保存，地图及事件哈希固定16位十六进制。原版空Slot、零概率Slot及所有六类媒介均保留。源版本共享的事件表不重复归入两版本，不假定实际可用性。原始数据保留在合法本地源目录，不提交数据库实体。

## 运行
```sh
python encounters/encounter_database.py --lgpe-source /local/LGPE_Resources --pkhex /local/PKHeX --output /local/encounter-db
```
不提供 --lgpe-source 则仅参考；可用 --public-reference 代替 --pkhex 获取固定公开 PKHeX 输入。自动检查 Git blob、真实参考字节回环、SQLite integrity/foreign_key_check、JSON/CSV逐行对照，临时目录成功后发布到新输出目录。不覆盖已存在输出，不允许在Hub或输入源目录生成。CI仅参考模式与合成原版测试，不上传生成数据，不宣称真实原版完整流程或合法性验证。

输出 encounters.sqlite、五张数据表的 JSON/CSV、receipt.json。下一步真实 LGPE 本地回放、BDSP Unity适配、ZA/SV/PLA/SWSH 原版导入、早期世代扩展、独立 PKL 生成。
