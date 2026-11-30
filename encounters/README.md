# EncounterResourceCore V1

遭遇资源归档：原版 Raw → 原生 Parsed JSON/CSV → Postprocessed 版本隔离、映射及合并 → PKHeX PKL → 验收。PKL 不是 Python pickle，也不是个体 PKM。

本阶段保存固定上游工具、测试及技术文档，详见 manifest.json。完整原版工作流需在各固定源仓库检出并提供合法本地输入；文档相对链接可能指向未复制的文件。

- PKHeX 通用 PKL ↔ JSON：上游记录 133 文件字节回环覆盖，语义适配不完整。
- SV 4.0.0：原始 M2/FlatBuffers 和 TRCOL，五张 PKL，碰撞所有权实验尚需验证。
- ZA 2.0.2：slot-set JSON 打包、普通及异次元 PKL 读取，完整 native dump 尚待验收。
- SWSH 1.3.2：明暗雷、巢穴、BCAT、极巨大冒险；区分 reference/native/candidate。
- PLA 1.1.1：GFPak 原生导出及 PKL 读写。
- BDSP、LGPE、早期世代：原生链路待继续核对。

不将参考 PKL 冒充 native；不将字节一致冒充游戏合法性。当前授权记录仅覆盖图片及关联元数据，因此原版数据与衍生数据实体暂不复制到公开总库。禁止提交 ROM、ExeFS、密钥及凭据；需要单独核实遭遇数据许可。

通用转换例：

```sh
python encounters/upstream/PKHeX/scripts/PKHeX-PKL-JSON.py export --input /local/PKHeX/PKHeX.Core/Resources --output /local/pkl-json
python encounters/upstream/PKHeX/scripts/PKHeX-PKL-JSON.py import --input /local/pkl-json --output /local/pkl-roundtrip --reference /local/PKHeX/PKHeX.Core/Resources
```

本次未执行原版全量生成或合法性 CI。

## EncounterDatabaseCore V2.0

[统一 SQLite / JSON / CSV 数据库及中文字段说明](../docs/ENCOUNTER_DATABASE_CORE_V2_0.md)。执行 `python encounters/encounter_database.py --help`。原版和参考层分离，映射候选不等于运行时编号。
