# v0.1.2_beta · Linux 解压运行包

上一个版本 `v0.1.1` 发布的是 `teamtype-edit` 技能。这次提供可直接运行的 Linux 程序。按 `uname -m` 选择 `x86_64` 或 `aarch64` 的 `tar.gz`，解压到同步目录外，让 Agent 按 `AGENTS.md` 安装。也可以直接运行 `./teamtype --version` 检查程序。

每个包只包含对应架构的 `teamtype`、Agent 安装说明、忽略规则模板、许可证和校验清单。源码和完整技能在本仓库。GitHub 自动生成的 Source code 是源码归档，安装时请选择名称以 `teamtype-wrapper-` 开头的运行包。

本版采用 [utf8-coding/teamtype v0.1.2_beta](https://github.com/utf8-coding/teamtype/releases/tag/v0.1.2_beta)，降低加载长编辑历史时的内存峰值，修复重启后重复导入编辑的问题，并支持带操作 ID 的脚本重试。AI 参与了本次开发。

## 从 v0.1.1 或 Teamtype 0.9.3 迁移

- 只装过技能的用户可以保留技能，按包内说明安装程序。需要 Agent 调用新程序编辑时，请同步更新[技能脚本](https://github.com/utf8-coding/teamtype-wrapper/tree/v0.1.2_beta/skill/teamtype-edit)。
- 已有同步副本的用户先停止本地进程，备份项目及 `.teamtype`，替换原路径的可执行文件，再在原目录运行 `teamtype join`。保留共享码、历史、忽略规则和原有 VS Code 扩展，无需重新加入。
- 只升级服务器时，官方 0.9.3 客户端可继续使用。管理员还需更新 `teamtype-update-check`，随后逐个重启项目。[服务器升级和回退说明](https://github.com/utf8-coding/teamtype-wrapper/tree/v0.1.2_beta/durable)包含可选的内存总量限制。
