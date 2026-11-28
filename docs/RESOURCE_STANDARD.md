# 资源目录与命名标准 V1

逻辑路径 `resources/<game>/<edition>/<platform>/<region>/<revision>/images/<category>/<usage>/...`。未确定值使用明确 unknown，不能猜版本。实际素材存储可用 sha256 内容寻址；不同游戏映射到同一 asset 不意味着它们具有相同原版来源。

## 分类
pokemon: portrait, box_icon, mugshot, artwork, silhouette, battle_front, battle_back, overworld, animation_frame
items: icon, artwork; balls: capture_icon, item_icon, artwork
ribbons, marks, markings, medals, achievements, badges
types: icon, label, symbol; tera_types; moves; move_categories; abilities（仅存在时）
wallpapers, origins, versions, languages, genders, status, overlays
trainers, characters, clothing, bag, donuts, flavor_powers, sandwiches, curry, maps, logos, illustrations, ui, atlases
旧世代扩展：tilesets, palettes, fonts, battle_backgrounds, accessories, seals, poketch, decorations, mail, contest, pokeblocks。

## 文件名示例（设计示例，非已导出）
- pokemon/portrait/pm0025_f000_gshared_a0_s0.png
- pokemon/box_icon/pm0025_f000_gfemale_a0_s1.png
- pokemon/battle_back/pm0006_f000_gshared_a0_s0_frame000.png
- items/icon/item_0851.png
- balls/capture_icon/ball_026.png
- wallpapers/wallpaper_000.png（按业务索引，原文件名另存）
- ribbons/ribbon_champion_galar.png
- types/icon/type_017.png

canonical form 采用稳定语义 ID，文件名 f 编号由映射分配，不能跨游戏直接假定原生 Form 相同。性别 shared/male/female/genderless/unknown；shiny normal/shiny/unknown/not_applicable；form_argument 保存原始值及语义，支持游戏专用扩展。无变体用明确通用值；不要复制图片冒充覆盖率。

## manifest
每个资源包必须具备 schema_version、source_id、source_revision、game release、asset 列表（路径/sha256/大小/宽高/用途/变体）、原生路径及映射证据。路径相对、禁止越界；转换产物记录原始资源和工具版本。
