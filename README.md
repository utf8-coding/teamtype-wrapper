# Teamtype 论文协作

服务器上常驻一个 Teamtype 节点，成员凭项目共享码加入，在本地保留同步副本。论文正文和 LaTeX 编译都在成员电脑上，服务器只负责同步和管理项目。

| 角色 | 运行环境 | 入口 |
| --- | --- | --- |
| 服务器管理员 | Linux + systemd + root | [`deploy/bootstrap`](https://github.com/utf8-coding/teamtype-wrapper/blob/main/deploy/bootstrap) · [管理员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/admin.md) |
| 成员 | Linux、macOS、Windows WSL | [`deploy/install-teamtype`](https://github.com/utf8-coding/teamtype-wrapper/blob/main/deploy/install-teamtype) · [成员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/user.md) |
| Agent | 已同步的本地目录 | [`teamtype-edit` 技能](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/SKILL.md) · [编辑指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/edit.md) |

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

也可以先 `git clone https://github.com/utf8-coding/teamtype-wrapper.git`，再执行 `sudo bash teamtype-wrapper/deploy/bootstrap ./tt-admin.pub`。脚本支持 x86-64 和 ARM64 Linux，首次部署会下载并校验官方预编译包，配置 `tt` 管理账号、项目服务模板和每日自动更新。项目存放在 `/home/tt/teamtype_share/`。

SSH 连接配置、项目管理命令和自动更新维护见[管理员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/admin.md)。

### 成员

在运行 `teamtype join` 的机器上执行。Windows 用户在 WSL 内执行，使用 VS Code Remote 时在远端环境执行：

```sh
curl -fsSL https://raw.githubusercontent.com/utf8-coding/teamtype-wrapper/main/deploy/install-teamtype | sudo bash
```

脚本会校验官方 Teamtype `0.9.3` 预编译包，默认安装到 `/usr/local/bin/teamtype`，支持 x86-64 和 ARM64 的 Linux 与 macOS。安装后运行 `teamtype --version` 核对版本。

加入项目、导入已有论文、VS Code 配置和常见问题见[成员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/user.md)。

## 系统结构

```mermaid
flowchart TB
    subgraph setup["服务器初始部署"]
        owner["服务器管理者<br/>已有 root 权限"]
        bootstrap["deploy/bootstrap<br/>sudo bash deploy/bootstrap &lt;PUBKEY&gt;"]
        inputs["部署输入<br/>&lt;PUBKEY&gt;（管理员 Ed25519 公钥）<br/>deploy/install-teamtype 下载官方预编译包<br/>deploy/teamtype-admin · deploy/teamtype-share@.service<br/>deploy/teamtype-update-check{,.service,.timer}<br/>templates/.teamtypeignore"]
        owner --> bootstrap
        inputs --> bootstrap
    end

    subgraph admin_machine["管理员电脑"]
        administrator["Teamtype 管理员"]
        ssh_config["~/.ssh/config<br/>别名 teamtype-admin<br/>私钥只留在管理员电脑"]
        ssh_call["运行<br/>ssh -T teamtype-admin &lt;CMD&gt; [ARGS...]"]
        administrator --> ssh_call
        ssh_config --> ssh_call
    end

    subgraph linux_server["Linux 服务器"]
        account["tt 管理账号 · SSH 22<br/>/home/tt/.ssh/authorized_keys<br/>公钥会话只运行管理脚本"]
        admin_cli["/usr/local/bin/teamtype-admin<br/>list · create &lt;PROJECT&gt; · code &lt;PROJECT&gt; · restarttt [&lt;PROJECT&gt;]<br/>rename &lt;OLD&gt; &lt;NEW&gt; · reset-code &lt;PROJECT&gt; · delete &lt;PROJECT&gt;"]
        ignore_template["/home/tt/teamtype_share/.templates/latex.ignore<br/>create 写入项目 .teamtypeignore<br/>匹配 LaTeX 中间文件"]
        unit["systemd 用户服务 · teamtype-share@&lt;PROJECT&gt;.service<br/>模板 /etc/systemd/user/teamtype-share@.service<br/>以 tt 运行，启用 linger 后随服务器开机启动"]
        server["/usr/local/bin/teamtype<br/>teamtype share --no-join-code --show-secret-address<br/>每个项目运行一个节点"]
        output["/home/tt/.local/state/teamtype/<br/>&lt;PROJECT&gt;.log 保存共享地址<br/>admin.lock 串行执行管理命令"]
        disk["/home/tt/teamtype_share/&lt;PROJECT&gt;/<br/>论文源码 · .teamtypeignore<br/>.teamtype/ 保存项目身份和同步状态"]
        trash["/home/tt/teamtype_share/.trash/<br/>保存已删除项目"]
        timer["teamtype-update-check.timer<br/>每天触发一次"]
        update_check["/usr/local/bin/teamtype-update-check<br/>发现新版时校验并安装 GitHub 稳定版<br/>失败详情见 journalctl -u teamtype-update-check.service -p err"]
        account --> admin_cli
        ignore_template -->|新建时复制规则| admin_cli
        admin_cli -->|启动、重启、停止和改名| unit --> server
        server <-->|同步论文和保存状态| disk
        admin_cli -->|删除项目时移动目录| trash
        server -->|公布共享地址| output
        output -->|管理命令读取地址| admin_cli
        timer -->|启动自动更新服务| update_check
        update_check -->|更新后重启运行中的项目| unit
    end

    peer_code["项目共享码文件 *.peer<br/>peer=&lt;PEER_ADDRESS&gt;"]

    subgraph member["成员电脑 · Linux / macOS / Windows WSL"]
        user["论文成员"]
        local_project["本地项目目录 &lt;PROJECT_DIR&gt;<br/>.teamtype/config 保存共享码<br/>main.tex 等文件是本地同步副本"]
        local_sync["在 &lt;PROJECT_DIR&gt; 运行 teamtype join<br/>保持同步进程运行"]
        vscode["VS Code · teamtype.teamtype<br/>编辑本地同步副本"]
        agent["Agent · 加载 teamtype-edit<br/>skill/teamtype-edit/SKILL.md<br/>按需读取 references/{admin,user,edit}.md"]
        wrapper["scripts/teamtype_wrapper.py --root &lt;PROJECT_DIR&gt;<br/>read_file &lt;PATH&gt; · edit_file（stdin JSON）"]
        build["LaTeX Workshop + 本地 TinyTeX<br/>.teamtypeignore 忽略生成的中间文件"]
        user --> local_sync
        user --> vscode
        user --> agent --> wrapper
        local_sync <-->|读取和更新副本| local_project
        vscode -->|提交协作编辑| local_sync
        vscode -->|编译和预览| build
        wrapper -->|read_file 读取文件| local_project
        wrapper -->|edit_file · teamtype client · JSON-RPC| local_sync
    end

    bootstrap -.->|登记管理员公钥| account
    bootstrap -.->|安装脚本、服务模板和忽略规则| admin_cli
    bootstrap -.->|安装并启用| timer
    ssh_call -->|管理员 SSH 连接| account
    admin_cli -->|create / code / reset-code 输出| peer_code
    peer_code -->|私密交付，保存为 .teamtype/config| local_project
    local_sync <-->|Teamtype 双向同步| server
    agent -.->|用户授权且提供管理员连接配置时| ssh_call
```

## 使用流程

### 管理员

```mermaid
flowchart TB
    admin["tt 管理员<br/>管理服务器 /home/tt/teamtype_share/&lt;PROJECT&gt;/"]
    cli["在管理员电脑运行<br/>ssh -T teamtype-admin &lt;CMD&gt; [ARGS...]"]
    admin --> cli
    cli --> list["list<br/>查看项目"]
    cli --> create["create &lt;PROJECT&gt;<br/>创建项目、开始同步并输出共享码"]
    cli --> restart["restarttt [&lt;PROJECT&gt;]<br/>重启指定项目，省略参数则重启全部运行中项目"]
    cli --> rename["rename &lt;OLD&gt; &lt;NEW&gt;<br/>改项目名，成员继续用原共享码和本地目录"]
    cli --> get["code &lt;PROJECT&gt;<br/>再次查看共享码"]
    cli --> reset["reset-code &lt;PROJECT&gt;<br/>保留论文，重建同步身份"]
    cli --> delete["delete &lt;PROJECT&gt;<br/>停止同步，将项目移到 .trash/"]
    create --> share["通过私密渠道交付 peer=&lt;PEER_ADDRESS&gt;"]
    get --> share
    reset --> join["把新码发给继续协作的人<br/>请他们从新的本地目录加入"]
```

完整操作见[管理员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/admin.md)。

### 成员

```mermaid
flowchart TB
    code["拿到项目共享码<br/>同项目成员共用 peer=&lt;PEER_ADDRESS&gt;"]
    install["安装 Teamtype 0.9.3<br/>用 VS Code 时安装 teamtype.teamtype 扩展"]
    config["新建空目录 &lt;PROJECT_DIR&gt;<br/>chmod 700 .teamtype · chmod 600 .teamtype/config"]
    join["在 &lt;PROJECT_DIR&gt; 运行 teamtype join（无参数）<br/>从 .teamtype/config 读取共享地址，保持运行"]
    edit["用本地 VS Code 打开 &lt;PROJECT_DIR&gt;<br/>或让 Agent 调用编辑脚本"]
    compile["用 LaTeX Workshop 和本地 TinyTeX 编译<br/>.teamtypeignore 忽略 LaTeX 中间文件"]
    code --> install --> config --> join --> edit --> compile
```

完整操作与排查见[成员指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/user.md)。

### Agent 编辑

```mermaid
flowchart TB
    join["在 &lt;PROJECT_DIR&gt; 运行 teamtype join<br/>等论文同步完成，保持进程运行"]
    skill["Agent 加载 teamtype-edit 技能<br/>python3 scripts/teamtype_wrapper.py --root &lt;PROJECT_DIR&gt;"]
    read["read_file &lt;PATH&gt;<br/>读取本地副本，例如 main.tex"]
    prepare["从刚读到的内容里选一段唯一匹配的原文<br/>准备替换后的文字"]
    edit["edit_file（stdin JSON）<br/>传入 path / old_text / new_text"]
    match{"原文在当前内容中唯一匹配？"}
    rpc["脚本通过 JSON-RPC 把修改发给本机 Teamtype"]
    sync["本机 Teamtype 应用修改并更新本地副本<br/>再通过 Teamtype 同步到服务器和其他在线成员"]
    retry["重新读取文件，补足原文上下文后再改"]
    check["重新读取文件，核对当前内容再决定是否重试"]

    join --> skill --> read --> prepare --> edit --> match
    match -->|是| rpc --> sync
    match -->|原文找不到或匹配多处| retry --> read
    rpc -.->|并发修改或结果不明| check --> read
```

调用方式与错误处理见[技能入口](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/SKILL.md) · [编辑指南](https://github.com/utf8-coding/teamtype-wrapper/blob/main/skill/teamtype-edit/references/edit.md)。

## 仓库结构

```
deploy/     服务器部署、成员安装、管理 CLI 与 systemd 单元
templates/  LaTeX 中间文件忽略规则
skill/      teamtype-edit 技能与编辑脚本
docs/       系统结构与角色流程图
```

私钥、`known_hosts` 和 `*.peer` 已在 `.gitignore` 中排除。
