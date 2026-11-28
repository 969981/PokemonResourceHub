# AGENTS.md — PokemonResourceHub

## 目标与范围
- 建设跨世代资源中心，从 GB/GBC/GBA/N64/GC/NDS/3DS/Switch 到后续平台；HOME、GO 与 PKHeX 分别视作服务/游戏/兼容来源。
- 优先图片资源及业务 ID 的双向映射；模型、材质、动画、地图作为可选扩展，不阻塞图片阶段。
- 保持大立绘 portrait、盒子小图标 box_icon、头像 mugshot、官方插画 artwork、战斗正背面 sprite 独立，不允许隐式混用。
- 不重复实现各上游的原版提取器；以版本化导出合同接入。

## 必读
修改之前阅读 README、docs/ARCHITECTURE.md、docs/RESOURCE_STANDARD.md、docs/DATABASE.md、docs/ROADMAP.md；PKHeX 相关任务另读 docs/PKHEX_COMPATIBILITY.md。

## 数据约束
1. 区分 canonical ID、游戏原生 ID、PKHeX 业务 ID、资源键和物理文件名。禁止用图片名/文本相同直接认定 ID 相同。
2. game、edition、platform、region、revision、DLC 与语言是独立信息；原版 ID 只能在相应命名空间及版本内解释。
3. Species/Form 不等于 Personal 索引；性别、异色、FormArgument、战斗方向、动画帧、调色板必须能独立描述。
4. shared 素材不等于雄性/雌性；未知不等于默认。不存在的形态/图片不造记录。旧世代不支持的属性或机制标为 not_applicable。
5. 每个真实映射须有 source、commit/revision、原版路径、证据、状态；推断与验证分离。不得将文件存在视为游戏合法性。
6. SHA256 去重只针对完全相同字节，不删除逻辑映射；原始与派生素材均保留追溯链。
7. 回退显式、可关闭、返回 match_status 和来源；禁止无提示跨形态/异色/用途替换。
8. 保持 CSV/JSON/SQLite 同源生成，迁移有版本；不手工修改生成数据库。
9. 不提交 ROM、密钥、账号、私有上游凭据或未经许可的图片。CI 可自动导出、校验及发布 catalog/redistribution.json 中所有者确认授权的图片；公开发布仅限验证产物，ROM、密钥及凭据仍禁止。
10. 固定上游 commit、输入 hash、导出器版本；所有异常写入审计，不吞掉错误。

## 工程与 Git
- 主分支 main 为稳定基线。初始化后使用 feat/、fix/、research/ 分支及 PR；不要擅自合并、强推或删分支。
- Python 负责导入/构建/审计；.NET SDK 负责 PKHeX 运行时兼容，避免 Core 绑定 System.Drawing；不提前引入服务器。
- 每个 PR 包含测试、影响范围、文档更新、未闭环项；CI 失败先修复，不降低校验门槛。
- 执行 python -m unittest discover -s tests -v 和 python -m resourcehub validate-catalog；有 schema 修改须测试空库初始化、外键、迁移及向后兼容。
- docs/ROADMAP.md 按 HUB 编号追踪；docs/logs/ 使用 YYYY-MM-DD.md 记录变更、上游证据、测试结果、下一步。仅实际通过验收的任务标 done。
