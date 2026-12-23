Windows x64 用户可以直接在 PowerShell 里运行 Teamtype，用原来的共享码加入 Linux 上的项目，在本地 VS Code 中协作编辑。

### 安装

下载 [Windows x64 运行包](https://github.com/utf8-coding/teamtype-wrapper/releases/download/v0.1.3_canary/teamtype-wrapper-v0.1.3_canary-windows-x86_64.tar.gz)，解压到项目目录之外。把下面这句话发给 Agent 就行。

> 请按解压目录里的 AGENTS.md 安装 Teamtype，并把 teamtype-edit 技能更新到最新版。

已有 VS Code 扩展可以继续用。装过旧技能的用户，推荐更新 [teamtype-edit](https://github.com/utf8-coding/teamtype-wrapper/tree/v0.1.3_canary/skill/teamtype-edit)。新版脚本可以在 Windows 上读取和修改协作文件，提交后断线时可以用同一操作 ID 重试。

### 本版支持什么

- 运行 `teamtype join` 加入项目，或用 `teamtype share` 从 Windows 发起共享。Windows 和 Linux 之间可以双向同步文本、图片等文件，也能同步改名和删除。
- 中文、空格和 `#` 可以出现在项目文件名中。程序记住每个编辑器打开文件时的地址，让远端修改回到相应的标签页。
- 保留 Linux Beta 的重启恢复和分批加载历史功能。程序重启时会先完成中断的写入，再同步离线修改。

[Windows 程序](https://github.com/utf8-coding/utf8coding-fix/releases/tag/v0.1.3_canary)来自 [utf8coding-fix 的 windows-canary 分支](https://github.com/utf8-coding/utf8coding-fix/tree/windows-canary)，已在 Wine 10 下与 Linux 节点互测。Windows 实机验证仍待完成。Linux 和 WSL 用户继续使用 [v0.1.2_beta](https://github.com/utf8-coding/teamtype-wrapper/releases/tag/v0.1.2_beta)。
