# 跨世代游戏覆盖规划

注册表见 catalog/games.json。所有条目默认 planned，后续按实际验收升级。游戏族可以共享数据，但版本/地区/修订须分开。

| 世代 | 平台 | 游戏族 |
|---|---|---|
| 1 | GB | Red/Green/Blue/Yellow |
| 2 | GBC/GB | Gold/Silver/Crystal |
| 3 | GBA | Ruby/Sapphire/Emerald/FireRed/LeafGreen |
| 3 | GC | Colosseum/XD/Box RS |
| 4 | NDS/Wii | Diamond/Pearl/Platinum/HGSS/Battle Revolution |
| 5 | NDS | Black/White/B2W2 |
| 6 | 3DS | XY/ORAS |
| 7 | 3DS | SM/USUM |
| 7 | Switch | LGPE |
| 8 | Switch | SWSH/BDSP/LA |
| 9 | Switch/Switch 2 | SV/ZA |
| 服务 | Switch/移动 | HOME/GO |
| 兼容 | PC | PKHeX |

额外预留 N64 Stadium、WiiWare My Pokémon Ranch、Bank 及后续作品，不以主系列世代强行约束独立衍生作。

## 接入要求
- GB/GBC: tile、palette、sprite front/back、动画（存在时）；原生种族索引与全国图鉴转换、区域版本差异。
- GBA: 压缩图形、调色板、普通/异色、正背面、道具、盒子图标、壁纸。
- NDS: NARC/图集、动画、形态、性别、壁纸；实际容器路径记录。
- 3DS: 立绘、盒子图标、3D/纹理、UI，独立版本/更新。
- Switch: 原版资源仓库导出合同；分别保留 portrait/box_icon、原始尺寸和版本证据。
- HOME: 原版立绘及小图标同时归档；编辑器运行时默认加载小图标。
- PKHeX: compatibility source，三套风格不能冒充特定原版游戏素材。

优先 HOME/PKHeX，随后 ZA/SV/SWSH/BDSP/LGPE/LA；前代可并行研究，不等待所有现代游戏结束。
