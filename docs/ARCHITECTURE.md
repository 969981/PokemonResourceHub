# 架构 V1

原版上游仓库（提取/逆向） → Importer（适配 manifest） → Normalizer（业务 ID 与分类） → Catalog/SQLite（索引与证据） → Resolver（显式选择/回退） → Exporter/SDK（PKHeX、Web、Tauri）。

## 层级
- resourcehub/catalog: 游戏注册表与资源分类。
- resourcehub/importers: 上游协议适配；游戏特有解码在原仓库。
- resourcehub/mapping: 原生 ID、PKHeX ID、canonical ID、证据。
- resourcehub/database: SQLite 初始化与后续迁移。
- resourcehub/resolver: 精确查询、版本选择、可选回退；必须返回来源与状态。
- resourcehub/exporters: CSV/JSON/SQLite 和资源包，确定性排序。
- resourcehub/validation: 路径/哈希/映射/覆盖率验收。
- sdk/dotnet: 后续跨平台 .NET API 与 PKHeX Drawing adapter。
- resources: 本地导入素材逻辑位置；真实资产默认不进入 Git。
- schemas: 数据库与导入 manifest 合同。

## 关键模型
GameFamily → GameEdition → GameRelease（平台、区域、版本、修订、DLC）；
CanonicalEntity → GameNativeMapping → ResourceMapping → Asset → SourceEvidence；
PKHeXAlias 是独立兼容命名空间。

版本选择与素材用途分开：当前盒子游戏决定显示风格，不应只按宝可梦出身游戏猜测。保存原版分辨率、透明通道、颜色调色板、图集裁剪、派生转换信息。前代战斗 sprite 还应支持方向/帧/动画/色板；GB 单色素材不自动补色冒充原版。

初版采用 Python + SQLite，后续 SDK 接口返回路径/流/元数据，不绑定 Bitmap。3D 模型、动画、地图属于独立包。
