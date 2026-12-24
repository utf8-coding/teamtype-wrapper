# Teamtype 论文协作

服务器上常驻一个 Teamtype 节点，成员凭项目共享码加入，在本地保留同步副本。论文正文和 LaTeX 编译都在成员电脑上，服务器只负责同步和管理项目。

| 角色 | 运行环境 | 入口 |
| --- | --- | --- |
| 服务器管理员 | Linux + systemd + root | [`deploy/bootstrap`](https://github.com/utf8-coding/teamtype-wrapper/blob/main/deploy/bootstrap) · [管理员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/admin.md) |
| 成员 | Linux x86-64、ARM64、Windows x64、WSL | [Linux 安装脚本](deploy/install-teamtype) · [成员指南](skill/teamtype-edit/references/user.md) |
| Agent | 已同步的本地目录 | [`teamtype-edit` 技能](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/SKILL.md) · [编辑指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/edit.md) |

## Windows x64 Alpha · v0.1.5_alpha

下载 [Windows 解压运行包](https://github.com/utf8-coding/teamtype-wrapper/releases/tag/v0.1.5_alpha)，让 Agent 按包内的 `AGENTS.md` 安装，并更新 [teamtype-edit 技能](skill/teamtype-edit)。可在 PowerShell 中直接运行 `teamtype join`，沿用原共享码和 VS Code 扩展。程序来自 [utf8coding-fix 的 windows-canary 分支](https://github.com/utf8-coding/utf8coding-fix/tree/windows-canary)，Windows 适配代码由 AI 编写。

## Linux Beta · v0.1.4_beta

从[发布页](https://github.com/utf8-coding/teamtype-wrapper/releases/tag/v0.1.4_beta)下载对应架构的 `tar.gz`，解压后让 Agent 按包内的 `AGENTS.md` 安装。解压后可直接运行 `./teamtype --version`。现有成员可以继续使用官方 0.9.3 和原来的 VS Code 扩展。

此版本采用 [utf8-coding/utf8coding-fix](https://github.com/utf8-coding/utf8coding-fix) 的 Linux 分支。AI 参与了本次修改，修复了快速输入时后台退出、编辑器重复发回远端修改等问题，改善了离线恢复和重连。详见[构建和恢复说明](durable/README.md)及[测试记录](durable/TEST-RESULTS.md)。

## 安装

### 服务器

服务器需要 Linux、systemd（含用户级 D-Bus 会话）、root 权限、OpenSSH（含 `ssh-keygen`）、Python 3、`curl`、`tar`、`sha256sum` 和 util-linux。先在管理员电脑生成 Ed25519 密钥对，把公钥 `tt-admin.pub` 传到服务器当前目录：

```sh
ssh-keygen -t ed25519 -f ./tt-admin
```

在服务器执行以下命令完成安装：

```sh
curl -fsSL https://github.com/utf8-coding/teamtype-wrapper/archive/refs/heads/main.tar.gz | tar xz && sudo bash teamtype-wrapper-main/deploy/bootstrap ./tt-admin.pub
```

也可以先 `git clone https://github.com/utf8-coding/teamtype-wrapper.git`，再执行 `sudo bash teamtype-wrapper/deploy/bootstrap ./tt-admin.pub`。脚本支持 x86-64 和 ARM64 Linux，首次部署会下载并校验 `utf8-coding/utf8coding-fix` 的 Linux 预编译包，配置 `tt` 管理账号、项目服务模板和每日自动更新。项目存放在 `/home/tt/teamtype_share/`，新项目模板包含忽略规则（`.vscode/`、`.latex-build/` 等）和空目录清理脚本 `tt-prune.sh`。

SSH 连接配置、项目管理命令和自动更新维护见[管理员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/admin.md)。

### 成员

在运行 `teamtype join` 的机器上执行。Windows 用户在 WSL 内执行，使用 VS Code Remote 时在远端环境执行：

```sh
curl -fsSL https://raw.githubusercontent.com/utf8-coding/teamtype-wrapper/main/deploy/install-teamtype | sudo bash
```

脚本会校验 `utf8-coding/utf8coding-fix` 的 `0.1.4_beta` 预编译包，默认安装到 `/usr/local/bin/teamtype`，支持 x86-64 和 ARM64 Linux。安装后运行 `teamtype --version` 核对版本。

在 VS Code 里协同编辑还需要安装 Teamtype 扩展 `teamtype.teamtype`。在运行 `teamtype join` 的同一环境（本机、WSL 或 VS Code Remote 的远端）的扩展面板里搜索 Teamtype 安装，或在对应环境执行：

```sh
code --install-extension teamtype.teamtype
```

装好后执行 `Developer: Reload Window`。扩展只负责启动 `teamtype client` 连接本地 daemon，后台仍需运行 `teamtype join`。如果 VS Code 报 `spawn teamtype ENOENT`，按[成员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/user.md)配置 `teamtype.configs` 中的绝对路径。

加入项目、导入已有论文、VS Code 配置和常见问题见[成员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/user.md)。

## 使用流程

### 管理员

```mermaid
flowchart TB
    cli["管理员电脑运行<br/>ssh -T teamtype-admin &lt;CMD&gt; [ARGS...]"]
    cli --> list["list<br/>列出项目"]
    cli --> create["create &lt;PROJECT&gt;<br/>建项目并启动同步"]
    cli --> get["code &lt;PROJECT&gt;<br/>查看当前共享码"]
    cli --> restart["restarttt [&lt;PROJECT&gt;]<br/>重启单个或全部运行中项目"]
    cli --> rename["rename &lt;OLD&gt; &lt;NEW&gt;<br/>改名，保留原共享码"]
    cli --> reset["reset-code &lt;PROJECT&gt;<br/>保留文件，换新共享码"]
    cli --> delete["delete &lt;PROJECT&gt;<br/>停服并移至 .trash/"]
    create --> share["私密交付 peer=&lt;PEER_ADDRESS&gt;"]
    get --> share
    reset --> join["发新码，成员从空目录重加"]
```

完整操作见[管理员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/admin.md)。

### 成员

```mermaid
flowchart LR
    install["安装 Linux Beta 或 Windows Alpha<br/>沿用现有 VS Code 扩展"]
    config["空目录 &lt;PROJECT_DIR&gt;<br/>写入 peer=&lt;PEER_ADDRESS&gt; → .teamtype/config<br/>权限：目录 700 · 文件 600"]
    join["运行 teamtype join<br/>无参数，常驻同步"]
    vscode["VS Code 协同编辑"]
    agent["Agent 调用 teamtype-edit"]
    compile["本地 LaTeX 编译<br/>.teamtypeignore 忽略中间文件"]

    install --> config --> join
    join --> vscode
    join --> agent
    join --> compile
```

完整操作与排查见[成员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/user.md)。

### Agent 编辑

```mermaid
flowchart LR
    join["前置：&lt;PROJECT_DIR&gt;<br/>运行 teamtype join"]
    read["read_file &lt;FILE&gt;<br/>读取本地副本"]
    edit["edit_file（stdin JSON）<br/>path / old_text / new_text"]
    match{"old_text 唯一匹配？"}
    rpc["JSON-RPC → teamtype client"]
    sync["更新副本并同步到服务器与成员"]
    retry["补足上下文重读"]
    check["重读核对结果"]

    join --> read --> edit --> match
    match -->|是| rpc --> sync
    match -->|未找到 / 多处匹配| retry --> read
    rpc -.->|并发冲突 / 结果不明| check --> read
```

调用方式与错误处理见[技能入口](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/SKILL.md) · [编辑指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/edit.md)。

## 仓库结构

```
deploy/     服务器部署、成员安装、管理 CLI 与 systemd 单元
templates/  忽略模板与空目录清理脚本（.teamtypeignore / tt-prune.sh）
skill/      teamtype-edit 技能与编辑脚本
docs/       系统结构与角色流程图
```

私钥、`known_hosts` 和 `*.peer` 已在 `.gitignore` 中排除。

## 系统结构

```mermaid
flowchart TB
    subgraph setup["服务器部署"]
        owner["部署者（root）"]
        inputs["部署输入<br/>&lt;PUBKEY&gt; · deploy/* · templates/*"]
        bootstrap["sudo bash deploy/bootstrap &lt;PUBKEY&gt;"]
        owner --> bootstrap
        inputs --> bootstrap
    end

    subgraph admin_machine["管理员电脑"]
        ssh_config["~/.ssh/config<br/>别名 teamtype-admin · 管理员私钥"]
        ssh_call["ssh -T teamtype-admin &lt;CMD&gt; [ARGS...]"]
        ssh_config --> ssh_call
    end

    subgraph linux_server["Linux 服务器"]
        account["tt 账号（SSH 22）<br/>authorized_keys 强制只运行管理脚本"]
        admin_cli["/usr/local/bin/teamtype-admin<br/>list | create | code | restarttt | rename | reset-code | delete"]
        ignore_template[".templates/latex.ignore · tt-prune.sh<br/>新建时复制为 .teamtypeignore · tt-prune.sh"]
        unit["systemd 用户服务（linger 开机自启）<br/>teamtype-share@&lt;PROJECT&gt;.service"]
        server["/usr/local/bin/teamtype share<br/>每项目一个常驻同步进程"]
        output["~/.local/state/teamtype/{&lt;PROJECT&gt;.log,admin.lock}<br/>共享地址日志 · 管理操作锁"]
        disk["/home/tt/teamtype_share/&lt;PROJECT&gt;/<br/>论文源码 · .teamtypeignore · tt-prune.sh · .teamtype/"]
        trash["/home/tt/teamtype_share/.trash/<br/>回收站（已删除项目）"]
        update_check["每日自动更新 · teamtype-update-check.{timer,service}<br/>校验安装新版并重启项目，失败写 journalctl"]
        account --> admin_cli
        ignore_template -->|复制规则| admin_cli
        admin_cli -->|启停 / 重启 / 改名| unit --> server
        server <-->|读写副本与状态| disk
        admin_cli -->|删除移入| trash
        server -->|写入地址| output
        output -->|读取地址| admin_cli
        update_check -->|更新后重启| unit
    end

    peer_code["共享码 *.peer<br/>peer=&lt;PEER_ADDRESS&gt;"]

    subgraph member["成员电脑（Linux / WSL）"]
        local_project["&lt;PROJECT_DIR&gt;/<br/>论文副本 · .teamtype/config"]
        local_sync["teamtype join<br/>常驻同步进程"]
        vscode["VS Code + teamtype 扩展"]
        agent["Agent（teamtype-edit 技能）<br/>按需读 references/{admin,user,edit}.md"]
        wrapper["teamtype_wrapper.py --root &lt;PROJECT_DIR&gt;<br/>read_file &lt;FILE&gt; | edit_file"]
        build["本地 LaTeX 编译<br/>.teamtypeignore 忽略中间文件"]
        local_sync <-->|更新副本| local_project
        vscode -->|协同编辑| local_sync
        vscode -->|编译预览| build
        agent --> wrapper
        wrapper -->|read_file| local_project
        wrapper -->|edit_file · JSON-RPC| local_sync
    end

    bootstrap -.->|登记公钥| account
    bootstrap -.->|安装脚本与模板| admin_cli
    bootstrap -.->|启用定时更新| update_check
    ssh_call -->|SSH 登录| account
    admin_cli -->|输出共享码| peer_code
    peer_code -->|私密交付| local_project
    local_sync <-->|实时同步| server
    agent -.->|授权后管理项目| ssh_call
```
