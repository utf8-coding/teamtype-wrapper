# Teamtype 系统结构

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
