---
name: teamtype-edit
description: 管理 Teamtype 项目、发放或重设共享码、在本机加入同步和协作编辑。用户提到 Teamtype 的安装、查看、创建、改名或删除项目、teamtype join、在 VS Code 共同编辑，或要求用 read_file / edit_file 修改论文、代码和 Markdown 时使用。
---

# 用 Teamtype 管理项目和协作写作

按用户请求加载对应指南。相对路径从本技能的 `SKILL.md` 所在目录解析。

| 用户想做什么 | 读取 |
| --- | --- |
| 查看、创建、改名或删除项目，查看或重设共享码，初始化服务器 | [管理员指南](references/admin.md) |
| 安装 Teamtype、用共享码加入、在 VS Code 协作或编译 | [成员指南](references/user.md) |
| 让 agent 读取或修改已同步的文件 | [编辑指南](references/edit.md) |

用户委托从建项目一路做到编辑时，先建项目并取得共享码，再加入本地空目录，最后读取或修改指定文件。每到一个步骤再读对应指南。已有共享码就从加入开始，已有正在同步的副本就直接编辑。用户询问操作方式时，给出对应命令。用户委托执行时，使用用户已有的连接配置、共享码和目录，按请求执行。

管理员通过 `tt` 账号运行服务器上的 `teamtype-admin`，成员凭项目的 `peer=...` 共享码加入。要把已有论文放进新建的空项目，先按成员指南导入。编辑时使用本技能目录的 `scripts/teamtype_wrapper.py`。

Teamtype 只同步文件，不跟踪目录。删除或改名前，先让所有 peer 关闭相关编辑器里的文件；否则开着该文件的 peer 会立即补回一个空文件，导致删不掉。删除文件后残留的空目录用项目根目录的 `tt-prune.sh` 清理（默认只列出，`--delete` 才删除）。模板默认忽略 `.vscode/`、`.latex-build/` 等本机配置和构建产物，VS Code 配置按本机维护，不参与同步。新增忽略规则只影响后续同步，已经进入 Teamtype 历史的文件不会自动删除。
