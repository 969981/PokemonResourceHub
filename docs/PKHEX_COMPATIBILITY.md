# PKHeX 兼容层

上游 https://github.com/kwsch/PKHeX 。固定 commit 而非浮动 master 后才生成基线。解析 Core 文本/Personal/枚举与 Drawing.PokeSprite、Drawing.Misc、WinForms 的 ResX。

- 物理文件名与 ResX key 分离，例如 b_100-1.png 与 b_100_1。
- b_ / a_ / c_ 分别是 classic/artwork/circular 风格，不能直接标成某个原版游戏。
- SpriteName 输入 Species/Form/Gender/FormArgument/Context/Shiny；特殊形态规则须对照上游源码及测试。
- bitem_ / aitem_ 道具；_ballN 捕获球。Ball ID 与 Item ID 独立转换。
- RibbonIndex 与 property name、计数缎带等级；壁纸版本/索引/地区变体。
- 提取属性、太晶、出身、标记、状态、背包、donut/flavor power 与其他 UI。
- PKHeX 7,405 张为此前未固定 commit 的目录清点基准，不是验收目标硬编码；重新扫描并报告差异。

## 适配接口（规划）
GetPokemonImage(gameRelease, species, form, gender, shiny, formArgument, usage)
GetItemImage / GetBallImage / GetRibbonImage / GetWallpaper
ResolvePkhexKey(project, key, context, style)

默认精确查询；可选 fallback 依次同游戏验证兼容版本、HOME 同用途同外观、PKHeX 同用途、显式降级、unknown。必须返回 requested/resolved 参数、match_status 和 trace。
原版 PKHeX 不能自动读取 SQLite，后续通过 Drawing 适配器/可用插件扩展点接入；不假设现成 API。导出器应支持资源键清单及 ResX 生成，运行时不需要所有原版图片。
