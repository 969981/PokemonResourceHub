# 数据库 V1

schema: schemas/database/001_initial.sql。当前是索引基础，不是完整 PKHeX 数据库。

game_family 与 game_release 分开；release 包含 edition/platform/region/revision/dlc。source 记录 revision、URI、许可状态。entity 使用 kind + canonical_key，支持 species/form/item/ball/ribbon/mark/type/wallpaper 等；native_mapping 保留 release、namespace、native_id 与证据。asset 是字节 SHA256 唯一对象；asset_origin 保存多个来源及原版路径。resource_mapping 保存用途、variant_key、状态与 evidence，兼容别名按 source/project/key 独立索引。派生素材通过 asset_derivation 追溯。

variant_key 是确定性 JSON 的字符串形式（后续 importer 实现），应独立保存 gender/shiny/form_argument/palette/frame/facing 等属性；空值不代表已验证默认。V1 允许候选映射共存，resolver 必须区分冲突并拒绝无规则选择。

后续版本增加结构化 pokemon_form、Personal、localization、ball_item_mapping 等业务表及迁移；当前不假装已经导入。
