# Teamtype 管理员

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

## 连接管理员入口

管理员用 `tt` 账号登录服务器，公钥在部署时登记。在管理员电脑的 SSH 配置里加一个别名，把地址和私钥换成自己的：

```sshconfig
Host teamtype-admin
    HostName teamtype.example.com
    Port 22
    User tt
    IdentityFile ~/.ssh/tt-admin
    IdentitiesOnly yes
```

之后运行管理员命令：

```sh
ssh -T teamtype-admin list
```

私钥、`known_hosts` 和共享码文件不放进项目仓库。

如果主机验证报错，检查 `UserKnownHostsFile` 是否指向已验证的服务器记录，再检查 `IdentityFile` 是否指向管理员自己的私钥。

## 操作项目

把下表中用户指定的命令和参数放到 SSH 别名 `teamtype-admin` 后面。项目名以小写英文字母开头，随后可以用小写字母、数字和连字符，长度为 1 到 32 个字符。

| 命令示例 | 结果 |
| --- | --- |
| `list` | 列出 `/home/tt/teamtype_share/` 下符合命名规则的项目目录。 |
| `create thesis` | 创建项目，写入 `.teamtypeignore` 与 `tt-prune.sh`，启动同步并输出 `peer=...`。对已有项目执行会启动服务并输出当前码，沿用已有规则。 |
| `restarttt thesis` | 重启 `thesis` 的同步服务，沿用共享码。省略项目名时，重启所有正在运行的项目。 |
| `code thesis` | 导出正在运行的项目的当前码，可重复导出。 |
| `rename old-name new-name` | 移动项目目录并切换同步服务。新名字已占用时命令会拒绝。正在同步的项目会短暂中断，成员沿用共享码和本地目录。 |
| `reset-code thesis` | 更换项目密钥和共享码，保留项目文件、Automerge 历史和待恢复的修改。继续协作的成员用新码从空目录加入。 |
| `delete thesis` | 停止同步并把项目移到服务器的 `/home/tt/teamtype_share/.trash/`。 |

新建项目的 `.teamtypeignore` 默认忽略 `.vscode/`、`.latex-build/`、LaTeX 中间文件等本机配置和构建产物。VS Code 的 `.vscode/` 配置按成员本机维护，不参与同步。

### 清理残留空目录

Teamtype 只同步文件，不删除目录。删文件或改目录名后，残留的空目录可在项目根目录运行 `./tt-prune.sh` 列出，加 `--delete` 删除。脚本会跳过隐藏目录（`.git`、`.teamtype`、`.vscode` 等）。要保留空目录，在目录里放一个 `.gitkeep` 文件。

删除或改名文件前，先让所有成员的编辑器关闭该文件；只要有一个 peer 还开着它，删除后会被立即补回一个空文件。新增忽略规则只影响后续同步；已经进入 Teamtype 历史的文件不会自动删除，要彻底移除需在所有 peer 上删除该文件，或让所有 peer 停止同步、删文件后重启。

### 保存新项目的共享码

把 `thesis` 换成目标项目名，将 `thesis.peer` 换成用户指定的保存位置。临时文件只允许当前用户读写，命令成功后才移入目标位置。

```sh
peer_file=./thesis.peer
draft=$(mktemp "${peer_file}.XXXXXXXX")
if ssh -T teamtype-admin create thesis > "$draft"; then
    mv -- "$draft" "$peer_file"
else
    rm -- "$draft"
fi
```

需要重新导出时，把 `create` 换成 `code`。取得完整的 `peer=...` 一行后，按需读取[成员指南](user.md)。

## 服务器部署与自动更新

服务器需要 Linux、systemd（含用户级 D-Bus 会话）、root 权限、OpenSSH（含 `ssh-keygen`）、Python 3、`curl`、`tar`、`sha256sum` 和 util-linux。

先在管理员电脑生成 Ed25519 密钥对（`ssh-keygen -t ed25519 -f ./tt-admin`），只把公钥 `tt-admin.pub` 传到服务器。在服务器准备好本仓库的 `deploy/` 和 `templates/` 后运行 `sudo bash deploy/bootstrap ./tt-admin.pub`（也可按仓库 README 的单行下载并执行）。脚本会在首次部署时下载并校验 `utf8-coding/utf8coding-fix` 的 Linux 预编译包，配置 `tt`、`/usr/local/bin/teamtype-admin`、systemd 用户服务模板和每日自动更新。项目放在 `/home/tt/teamtype_share/`，新项目用这里的 `.templates/latex.ignore` 生成 `.teamtypeignore`，并复制 `.templates/tt-prune.sh`。

`teamtype-update-check.timer` 每天检查 `utf8-coding/utf8coding-fix` 的新版 Linux Beta 和正式版，跳过 Windows Alpha 和 Canary。更新后逐个重启运行中的项目，重启失败会恢复旧程序。更新失败时用以下命令查看日志。

```sh
sudo journalctl -u teamtype-update-check.service -p err
```

`teamtype-memory-guard.service` 持续检查内存。可用内存低于 600 MiB、内存压力 PSI 超过 25%、任意 `teamtype` 进程 RSS 达到 800 MiB，或 `kcompactd` 阻塞时，脚本按 RSS 从大到小停止 Teamtype 服务并清理残留进程，避免内存耗尽导致机器卡死。停止后内存恢复并满足重启条件时，脚本会按 30 秒初始间隔逐个尝试重启被停掉的服务；重启后 20 秒内再次触发则退避为 60 秒、120 秒，连续 3 次失败后放弃自动重启。阈值可以用 `/etc/default/teamtype-memory-guard` 中的 `TEAMTYPE_GUARD_TRIGGER_MB`、`TEAMTYPE_GUARD_TRIGGER_PSI`、`TEAMTYPE_GUARD_MAX_PROCESS_MB`、`TEAMTYPE_GUARD_RESTART_DELAY_SECONDS`、`TEAMTYPE_GUARD_MAX_RESTART_ATTEMPTS`、`TEAMTYPE_GUARD_RESUME_MB` 等环境变量覆盖，查看动作日志：

```sh
sudo journalctl -u teamtype-memory-guard
```

关闭自动更新：

```sh
sudo systemctl disable --now teamtype-update-check.timer
```
