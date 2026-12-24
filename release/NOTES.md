Linux Beta 修复了 VS Code 快速输入时同步进程退出、远端编辑被重复发回，以及部分特殊文件名导致的同步问题。使用本地 VS Code、WSL 或 Remote SSH 时，请在运行 `teamtype join` 的环境里更新程序，继续使用原来的项目、共享码和扩展。

### 这次改了什么

- 编辑器只保存了部分修改时，程序会从最后确认的版本合并离线输入和撤销。两个人独立输入相同文字时，会保留两笔操作。中间版本被覆盖且没有保存记录时仍可能出现重复，详见[测试记录](https://github.com/utf8-coding/teamtype-wrapper/blob/v0.1.4_beta/durable/TEST-RESULTS.md)。
- 首次加入失败会自动重试。已有项目可以离线启动，恢复连接后继续同步。
- 更新管理脚本后，`reset-code` 更换共享码时会保留编辑历史和待恢复的修改。
- Agent 在提交后断线，可以用同一操作 ID 重试。即使文件后来被删，脚本也能查到已经完成的操作。

### 下载和安装

按 `uname -m` 选择 [Linux x86-64](https://github.com/utf8-coding/teamtype-wrapper/releases/download/v0.1.4_beta/teamtype-wrapper-v0.1.4_beta-linux-x86_64.tar.gz) 或 [Linux ARM64](https://github.com/utf8-coding/teamtype-wrapper/releases/download/v0.1.4_beta/teamtype-wrapper-v0.1.4_beta-linux-aarch64.tar.gz)。解压后，把下面这句话发给 Agent。

> 请按解压目录里的 AGENTS.md 安装 Teamtype，并把 teamtype-edit 技能更新到最新版。

推荐同时更新 [teamtype-edit](https://github.com/utf8-coding/teamtype-wrapper/tree/v0.1.4_beta/skill/teamtype-edit)。程序和对应源码见 [utf8coding-fix](https://github.com/utf8-coding/utf8coding-fix/releases/tag/v0.1.4_beta)。
