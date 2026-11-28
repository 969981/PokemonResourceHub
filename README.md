# PokemonResourceHub

跨世代、跨游戏、跨平台的宝可梦资源索引与兼容中心。目标是让 PKHeX、HOME 编辑器、Web 和第三方工具按业务 ID 找到指定游戏的原版大立绘、盒子小图标、道具、精灵球、缎带、证章、属性、壁纸及其他素材。

## 当前状态
V0.1 框架阶段；尚未导入真实游戏素材，也未验证 PKHeX 全量映射。游戏注册表中的 planned 表示未来支持，不表示已完成提取。

## 文档
- [AGENTS.md](AGENTS.md)：开发及 AI 协作规范
- [架构](docs/ARCHITECTURE.md)
- [资源标准](docs/RESOURCE_STANDARD.md)
- [游戏覆盖规划](docs/GAME_COVERAGE.md)
- [PKHeX 兼容设计](docs/PKHEX_COMPATIBILITY.md)
- [开发路线图](docs/ROADMAP.md)
- [导入与验收流程](docs/IMPORT_VALIDATION.md)
- [资源许可](docs/ASSET_POLICY.md)
- [数据字典](docs/DATABASE.md)

## 快速开始
Python 3.10+，当前框架只依赖标准库。

```sh
python -m unittest discover -s tests -v
python -m resourcehub validate-catalog
python -m resourcehub init-db --out build/pokemon_resources.sqlite
```

## 仓库分工
上游原版资源仓库专注提取、解码和原生证据；本仓库专注统一 ID、资源索引、映射、校验及发布。PKHeX 作为兼容来源，不是游戏原版素材的唯一事实来源。后续提供 .NET SDK、CLI 和按需资源包。源码、映射与授权素材分开管理；不提交 ROM、密钥或未经授权的游戏资产。

## PKHeX baseline
See [PKHeX baseline](docs/PKHEX_BASELINE.md) for pinned import and current limitations.

## Unified runtime catalog V2
See [Unified catalog V2 / Resolver V1](docs/UNIFIED_CATALOG_V2.md). Build from pinned actual image snapshot; do not mix generated V1 and V2 databases.

## Local image explorer
Run `python -m resourcehub.browser --db path/to/pokemon_resources.sqlite --assets path/to/image-assets` and open http://127.0.0.1:8765. V2 catalogs only, read-only, source/category/path/hash/business-key search, pagination and provenance details. The eight-source catalog is generated only after both LA and BDSP auxiliary packages publish; targeted native mappings remain candidates.
