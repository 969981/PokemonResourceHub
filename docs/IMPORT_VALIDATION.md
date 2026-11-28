# 导入与验收

1. 注册 game/edition/release 与来源，固定上游 commit、版本或输入 hash。
2. 读取上游 manifest，只接受受支持 schema。禁止越界/绝对路径，验证 SHA256 和实际文件。
3. 分类资源用途，保留原始文件名、ResX key、归档路径、纹理/帧/调色板。
4. 建立 canonical/native/PKHeX 映射，记录 verified/inferred/unmapped/conflict/not_applicable；未知记录保留，不造 ID。
5. 事务写入 SQLite；检查外键、唯一性、资源存在性、像素/尺寸、重复数据、双向可查询。
6. 导出 CSV/JSON/SQLite 及 manifest、coverage、issues 报告；同输入同版本应确定性输出。
7. 默认 CI 仅合成测试，不需要 ROM/私有素材。实际导入运行于用户授权环境；发布前另做授权检查。

后续跨仓库通过明确的只读授权取回产物，不把写 token 用于读；不自动向上游回写，不将凭据打印到日志。
