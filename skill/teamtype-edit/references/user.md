# Teamtype 成员

```mermaid
flowchart LR
    install["安装 Teamtype 0.9.3<br/>VS Code 另装 teamtype 扩展"]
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

## 安装 Teamtype

拿到本项目的 `deploy/` 时，可以从项目目录运行 `sudo bash deploy/install-teamtype`，把校验过的官方 Teamtype `0.9.3` 预编译包安装到 `/usr/local/bin/teamtype`。单独使用本技能时，可以从下表选择安装渠道。

| 安装渠道 | 命令或安装包 |
| --- | --- |
| Cargo，固定为项目使用的版本 | `cargo install --locked --version 0.9.3 teamtype` |
| Arch Linux | `sudo pacman -S teamtype` |
| Homebrew | `brew install teamtype` |
| Nix 临时环境 | `nix shell nixpkgs#teamtype` |
| GitHub | 选择对应系统和架构的预编译包，解包后把 `teamtype` 放到 `PATH` 中。 |

包管理器的版本随软件源更新，用 `teamtype --version` 核对版本。Ubuntu 和 Debian 的用户可用 GitHub 二进制包或固定版本的 Cargo 命令。Windows 用户在 WSL 内安装 Linux 版，把本地同步目录放在 WSL 的 Linux 主目录下。若使用 VS Code，在运行 `teamtype join` 的同一环境里安装 `teamtype.teamtype` 扩展：

```sh
code --install-extension teamtype.teamtype
```

装好后执行 `Developer: Reload Window`，并确保扩展进程的 `PATH` 能找到 `teamtype`。扩展只负责启动 `teamtype client` 连接本地 daemon，后台仍需运行 `teamtype join`。[官方安装说明](https://github.com/teamtype/teamtype/blob/v0.9.3/README.md#-installation) · [0.9.3 二进制包](https://github.com/teamtype/teamtype/releases/tag/v0.9.3)

## 加入项目

`project_dir` 是用户选定的空目录，`peer_file` 是收到的共享码文件。文件内容是完整的一行 `peer=...`。

把整行 `peer=...` 保存到 `.teamtype/config`，再运行不带参数的 `teamtype join`。`teamtype join` 的位置参数接收形如 `7-word-word` 的一次性邀请码。如果看到 `A code must contain at least one '-'`，检查共享地址是否写在配置文件里。

```sh
project_dir="$HOME/work/paper"
peer_file="$HOME/thesis.peer"
mkdir -p -- "$project_dir"
install -d -m 0700 "$project_dir/.teamtype"
install -m 0600 "$peer_file" "$project_dir/.teamtype/config"
cd -- "$project_dir"
teamtype join
```

`teamtype join` 是持续运行的同步进程。由 agent 执行时，在工具支持后台命令的情况下让它在后台运行，查看 `.teamtype/socket` 和预期论文文件是否出现。刚创建的项目可能没有论文文件。暂时发现不了节点时，先核对共享码和网络，再重试。项目改名后继续用已有副本。共享码重设后，用新码从新的空目录加入。

## 导入已有论文

要把现有论文放进新建的空项目，先加入，再复制用户指定的源码和资源到本地同步目录。保留本地 `.teamtype/` 中的同步配置和项目已经同步下来的 `.teamtypeignore`。待源码同步后，再按编辑指南修改已有文件。

## 编辑和编译

用 VS Code 打开本地副本，再用 Teamtype 扩展编辑。需要 agent 修改时加载[编辑指南](edit.md)。本地编译可用 LaTeX Workshop 和 TinyTeX。项目的 `.teamtypeignore` 默认忽略 `.vscode/`、`.latex-build/` 和 LaTeX 中间文件；`.vscode/` 里的配置是本机的，不参与同步。

## 删除、改名和空目录

Teamtype 只同步文件，不跟踪目录。删除或改名文件前，先关闭所有成员编辑器里打开的相关文件；否则开着该文件的 peer 会立即补回一个空文件，文件就删不掉。

文件删除后，其他 peer 只会少文件，空目录还在。在项目根目录运行 `./tt-prune.sh` 列出残留空目录，`./tt-prune.sh --delete` 删除；脚本会跳过 `.git`、`.teamtype`、`.vscode` 等隐藏目录。要保留空目录，在目录里放一个 `.gitkeep` 文件。

## 常见问题

**`teamtype: command not found`**

通过 Cargo 安装时，需要把 `~/.cargo/bin` 加入 `PATH`：

```sh
. "$HOME/.cargo/env"
```

**VS Code 报 `spawn teamtype ENOENT`**

VS Code 扩展进程不读取交互式终端的 `PATH`。在对应环境（本机、WSL 或 Remote）的 VS Code 设置里指定绝对路径，然后执行 `Developer: Reload Window`：

```json
{
    "teamtype.configs": {
        "teamtype": {
            "cmd": ["/usr/local/bin/teamtype", "client"],
            "rootMarkers": [".teamtype"]
        }
    }
}
```

**`parent directory of the socket must only be accessible by the current user`**

`.teamtype` 目录需要当前用户独占：

```sh
chmod 700 .teamtype
chmod 600 .teamtype/config
```

Windows 的 `C:`、`D:` 盘在 WSL 里默认挂载为 `777`，无法满足这个检查。把同步目录建在 WSL 的 Linux 主目录下。
