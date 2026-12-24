Windows x64 Alpha 可直接在 PowerShell 中运行。用原共享码加入 Linux 项目，或在 Windows 上发起共享。已有 VS Code 扩展可以继续用。

### 这次改了什么

- 修复快速输入时后台退出、清空后仍显示未保存、远端编辑被重复发回等问题。
- 改善编辑器保存到一半时的恢复，保留离线输入和撤销。中间版本被覆盖且没有保存记录时，仍可能重复插入。
- 首次连接失败会自动重试。已有项目可以离线启动，并尝试通过上次连接成功的地址重连。

### 下载和安装

下载 [Windows x64 运行包](https://github.com/utf8-coding/teamtype-wrapper/releases/download/v0.1.5_alpha/teamtype-wrapper-v0.1.5_alpha-windows-x86_64.tar.gz)，解压到项目之外。把下面这句话发给 Agent。

> 请按解压目录里的 AGENTS.md 安装 Teamtype，并把 teamtype-edit 技能更新到最新版。

推荐同步更新 [teamtype-edit](https://github.com/utf8-coding/teamtype-wrapper/tree/v0.1.5_alpha/skill/teamtype-edit)，旧脚本可能无法识别 Alpha 版本号。

[Windows 程序和源码](https://github.com/utf8-coding/utf8coding-fix/releases/tag/v0.1.5_alpha)已在 Wine 10 下和 Linux 双向互测，尚未在 Windows 实机上验证。WSL 用户请安装 [Linux Beta](https://github.com/utf8-coding/teamtype-wrapper/releases/tag/v0.1.4_beta)。
