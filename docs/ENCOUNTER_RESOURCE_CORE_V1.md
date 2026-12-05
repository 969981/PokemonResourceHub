# EncounterResourceCore V1

入口：[encounters](../encounters/README.md)，[固定来源及数据索引](../encounters/manifest.json)。

数据阶段：原版资源（本地、只读、哈希）→ 原生字段解析 → 后处理（版本/地点/形态/触发条件/权重/去重/合并）→ PKHeX 资源格式 → 验收。原生数据、PKHeX 参考、候选、编辑数据必须分离；不将 PKL 当成 Python pickle。

本地恢复已索引的数据：先准备相应固定提交的合法本地 Git checkout（目录形如 /local/sources/969981/SWSH_Resources），然后执行：

```sh
python encounters/local_materialize.py --sources /local/sources --output /local/encounter-payloads
```

工具检查原始 Git blob 和长度，并生成 SHA256 receipt；仅恢复 manifest 实际列出的数据，不下载、不发布、不重建 ROM。当前数据索引覆盖 SWSH 和 ZA，其他来源的实体索引未闭环。独立原生导出需参照对应上游完整工作区。复制的技术文档和工具保留上游 commit、文件路径、blob；不含第三方依赖全量镜像。上游所述结果不是本次 CI 结果。

目前公开再分发记录仅覆盖图片及关联元数据，未将原版遭遇二进制和派生数据实体复制进公开总库；许可需另行核实。
