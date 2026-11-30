# Teamtype 系统结构

```mermaid
flowchart TB
    subgraph setup["服务器部署"]
        owner["部署者（root）"]
        inputs["部署输入<br/>&lt;PUBKEY&gt; · deploy/* · templates/.teamtypeignore"]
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
        ignore_template[".templates/latex.ignore<br/>新建时复制为 .teamtypeignore"]
        unit["systemd 用户服务（linger 开机自启）<br/>teamtype-share@&lt;PROJECT&gt;.service"]
        server["/usr/local/bin/teamtype share<br/>每项目一个常驻同步进程"]
        output["~/.local/state/teamtype/{&lt;PROJECT&gt;.log,admin.lock}<br/>共享地址日志 · 管理操作锁"]
        disk["/home/tt/teamtype_share/&lt;PROJECT&gt;/<br/>论文源码 · .teamtypeignore · .teamtype/"]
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

    subgraph member["成员电脑（Linux / macOS / WSL）"]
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
