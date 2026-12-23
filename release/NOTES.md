这次把 Teamtype 程序也打进了压缩包。解压后，把目录交给 Agent 就能安装，省去了单独下载程序和配置路径的步骤。

### 这次改了什么

- **修复重启后同一段文字出现两次的问题。** 旧版收到一段文字后，可能已经更新了文件，却还没保存编辑历史就退出了。重启时，它会把这段文字当成一次新的离线输入。本版先保存编辑记录，再更新文件。重启时先完成上次中断的写入，再同步你离线期间的修改。
- **降低打开老项目时的内存峰值。** 程序会分批读取历史，定期保存快照。在同一份测试历史上，首次启动的内存峰值从 1,294 MiB 降至 341 MiB，耗时从 4.31 秒增至 6.55 秒。保存快照后再启动只用了 1.02 秒。[查看测试条件和数据](https://github.com/utf8-coding/utf8coding-fix/releases/tag/v0.1.2_beta)。
- **Agent 断线后可以重试同一次编辑。** 新版 `teamtype-edit` 支持给修改指定 `operation_id`。如果 Agent 提交后没收到回复，用相同 ID 和参数在原项目重试，已经写入的内容只会出现一次。

### 下载和安装

按 `uname -m` 的结果选择 [Linux x86-64](https://github.com/utf8-coding/teamtype-wrapper/releases/download/v0.1.2_beta/teamtype-wrapper-v0.1.2_beta-linux-x86_64.tar.gz) 或 [Linux ARM64](https://github.com/utf8-coding/teamtype-wrapper/releases/download/v0.1.2_beta/teamtype-wrapper-v0.1.2_beta-linux-aarch64.tar.gz)。解压后，给 Agent 发这句话就行。

> 请按解压目录里的 AGENTS.md 安装 Teamtype，并把 teamtype-edit 技能更新到最新版。

**已经在用 Teamtype？** 停止本机的同步进程，替换原来的 `teamtype`，再按原命令启动。项目目录、共享码和 VS Code 扩展都可以沿用。如果你装过 `v0.1.1` 的技能包，推荐一起更新 [teamtype-edit](https://github.com/utf8-coding/teamtype-wrapper/tree/main/skill/teamtype-edit)，让 Agent 识别新版程序并使用断线重试。
