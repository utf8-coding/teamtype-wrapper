# Windows x64 · Teamtype 0.1.5_alpha

在同步项目之外解压。按 `SHA256SUMS` 核对文件，用 PowerShell 运行 `.\teamtype.exe --version`，确认显示 `0.1.5_alpha`。

## 安装

将 `teamtype.exe` 放到用户的 `%LOCALAPPDATA%\Programs\Teamtype`，把该目录加入用户 `Path`。如果已有安装，关闭正在使用该程序的进程，替换原路径的可执行文件即可。重开 PowerShell，执行 `Get-Command teamtype` 和 `teamtype --version` 核对路径和版本。重开 VS Code 让它读到新的 `Path`。原有 `teamtype.teamtype` 扩展可继续使用。

推荐从 [teamtype-edit](https://github.com/utf8-coding/teamtype-wrapper/tree/v0.1.5_alpha/skill/teamtype-edit) 更新完整技能。旧脚本可能无法识别 Alpha 版本。需要 Agent 编辑文件时使用 Windows Python 3.13 运行 `scripts/teamtype_wrapper.py`，按技能里的编辑指南发送 UTF-8 JSON。

## 加入已有项目

在用户指定的空目录里新建 `.teamtype` 文件夹。把用户提供的整行 `peer=...` 写入 `.teamtype\config`，用无 BOM 的 UTF-8 编码。共享码仅保存在本地。运行 `teamtype join`，等文件同步完成，在 VS Code 打开这个目录。下次在原目录重新运行 `teamtype join` 即可。已有 WSL 副本的用户可用原共享码加入新的 Windows 目录。

## 发起共享

在项目目录执行 `teamtype share`。新项目可以先把 `templates\.teamtypeignore` 复制到项目根目录，保留已有项目的忽略规则。Windows 和 Linux 协作时，文件名应符合 Windows 规则，避免项目里存在仅大小写不同的两个文件。
