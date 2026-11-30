# Teamtype 管理员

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
| `create thesis` | 创建项目，写入 `.teamtypeignore`，启动同步并输出 `peer=...`。对已有项目执行会启动服务并输出当前码，沿用已有规则。 |
| `restarttt thesis` | 重启 `thesis` 的同步服务，沿用共享码。省略项目名时，重启所有正在运行的项目。 |
| `code thesis` | 导出正在运行的项目的当前码，可重复导出。 |
| `rename old-name new-name` | 移动项目目录并切换同步服务。新名字已占用时命令会拒绝。正在同步的项目会短暂中断，成员沿用共享码和本地目录。 |
| `reset-code thesis` | 保留项目文件，生成新的同步身份和共享码。继续协作的成员用新码从空目录加入。 |
| `delete thesis` | 停止同步并把项目移到服务器的 `/home/tt/teamtype_share/.trash/`。 |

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

先在管理员电脑生成 Ed25519 密钥对（`ssh-keygen -t ed25519 -f ./tt-admin`），只把公钥 `tt-admin.pub` 传到服务器。在服务器准备好本仓库的 `deploy/` 和 `templates/` 后运行 `sudo bash deploy/bootstrap ./tt-admin.pub`（也可按仓库 README 的单行下载并执行）。脚本会在首次部署时下载并校验官方预编译包，配置 `tt`、`/usr/local/bin/teamtype-admin`、systemd 用户服务模板和每日自动更新。项目放在 `/home/tt/teamtype_share/`，新项目用这里的 `.templates/latex.ignore` 生成各自的 `.teamtypeignore`。

`teamtype-update-check.timer` 每天检查并安装 GitHub 最新稳定版，更新后重启运行中的项目，重启失败会恢复旧程序。更新失败时查看日志：

```sh
sudo journalctl -u teamtype-update-check.service -p err
```

关闭自动更新：

```sh
sudo systemctl disable --now teamtype-update-check.timer
```
