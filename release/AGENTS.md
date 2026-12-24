# 安装 Teamtype 0.1.4_beta

这个目录是 Linux 运行包。先核对 `uname -m` 和下载的包名，再运行 `sha256sum -c SHA256SUMS` 及 `./teamtype --version`。程序可以从这个目录直接运行，不需要编译。将整个运行包放在同步目录外。

## 成员端

首次安装时，把 `teamtype` 放到用户的 `~/.local/bin/` 或用户指定的目录，保留执行权限。用 `command -v teamtype` 检查终端实际使用的路径。WSL 使用这个 Linux 包，原生 Windows x64 使用 [Alpha 运行包](https://github.com/utf8-coding/teamtype-wrapper/releases/tag/v0.1.5_alpha)。

升级时记录正在运行的项目目录和原启动命令。先停止要升级的进程，备份项目及 `.teamtype`，再将新程序原子替换到原来的路径。在原目录按原命令启动，检查 `.teamtype/socket` 和同步状态。保留原有共享码和 VS Code 扩展。只升级服务器时，现有成员无需操作。

新加入项目时，按[成员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/v0.1.4_beta/skill/teamtype-edit/references/user.md)使用用户提供的共享码。共享码只写入本机项目的 `.teamtype/config`，不要提交到 Git。

## 服务器与 Agent 技能

已有服务器的程序路径通常是 `/usr/local/bin/teamtype`。升级后按项目依次重启，核对每个项目的共享码。旧服务器还需从[同版本部署目录](https://github.com/utf8-coding/teamtype-wrapper/tree/v0.1.4_beta/deploy)更新 `teamtype-admin`、`teamtype-update-check` 和 `teamtype-memory-guard`。首次部署和可选内存限制见[部署说明](https://github.com/utf8-coding/teamtype-wrapper/tree/v0.1.4_beta/durable)。

推荐从[同版本技能目录](https://github.com/utf8-coding/teamtype-wrapper/tree/v0.1.4_beta/skill/teamtype-edit)安装完整的 `teamtype-edit` 技能，使用新版编辑命令和断线重试功能。

若需回退，先正常停止。若 `.teamtype/pending-v1` 仍存在，先用本版完成恢复。保留最新项目文件和历史，换回旧程序后启动。
