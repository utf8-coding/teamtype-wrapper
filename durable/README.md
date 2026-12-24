# Teamtype 0.1.4_beta 持久化修复版

[2026-12-24 测试记录和复测命令](TEST-RESULTS.md)列出了旧版故障和修复后的结果。以下编辑器保存逻辑从 `v0.1.4_beta` 开始提供。

只升级服务器的 `share`，就能解决这个节点在重启后把已收到的修改重新生成一遍的问题。成员仍可用官方 0.9.3 加入。其他节点如果把一次修改生成了两个独立操作，服务器会保留两次插入。多人在同一位置输入相同文字，也会得到两个独立操作。

| 修改从哪里产生 | 哪一端需要修复版 | 作用 |
| --- | --- | --- |
| 节点重启时重新导入磁盘文件 | 发生重启的 `share` 或 `join` | 从日志恢复原有 Automerge 操作，保留离线修改 |
| VS Code 同时处理多个文件、自动保存和远端编辑 | 发生编辑的 VS Code | 每个文件单独排队，保留未确认的操作和请求 ID，等后台确认后再保存 |
| VS Code 先从磁盘重新加载，后收到远端通知 | VS Code 连接的本地后台 | 后台先保存 Automerge 操作，让打开文件的编辑器写工作文件，兼容官方 0.8.2 扩展 |
| 脚本提交后连接中断，重发同一请求 | 脚本和它连接的本地 daemon | 用固定的 `operation_id` 查本项目的执行记录 |

## 存储与恢复

启用持久化后，修复版 daemon 会锁定项目，第二个修复版实例无法同时启动。第一次启动仍按上游规则比较 `.teamtype/doc` 和磁盘。旧版本留下的差异可能来自真实离线修改，也可能来自尚未保存的远端操作，修复版不能追溯区分。第一次完整保存后，新操作按以下顺序处理。

1. 文档线程在内存中计算修改，先把待替换的文件写入 `.teamtype/share-stage-*`，再把 Automerge 增量、`doc` 原末尾的位置和摘要、文件替换前后的摘要及可选请求记录写入 `.teamtype/pending-v1`。文件和目录都会同步到磁盘。
2. 日志写入成功后，节点通过原子重命名替换文件。用户在修复版 VS Code 插件中清空文件时，节点先通知插件保存。最多等待 200 毫秒，若插件未写入空文件，节点会完成写入。删除文件时，节点先把原文件移入暂存目录。重启时根据日志和暂存目录判断文件是否已替换。文件和 `.teamtype` 需要位于同一文件系统。
3. 节点向 `.teamtype/doc` 追加原始增量，保存请求记录，清除已完成的日志。然后才通知编辑器、返回成功、发送本地修改或确认收到远端修改。写入失败时进程退出，调用方可能收到断开连接。已经写入日志的操作会在重启时完成。
4. 恢复时先补全中断的写入，再扫描工作目录。若用户在替换前离线修改了文件，程序从替换前的版本导入修改，再合并已保存的远端操作。若文件已替换，程序从替换后的版本导入修改。

`.teamtype/receipts-v1` 每个带 ID 的请求占 64 字节，记录 ID 和请求内容的摘要。查记录先于编辑器版本检查和位置转换。相同 ID 和请求返回 `already_applied`，同一 ID 配上不同参数会被拒绝。记录只属于原节点的这个项目，不能换节点重试。普通 JSON-RPC `id` 只用于匹配响应。重建项目历史或更换项目身份后，请为新操作生成新 ID。

编辑器打开文本文件后，后台会先把操作写进 `.teamtype/doc`，再通知编辑器或回复成功。编辑器负责把内容保存到工作文件。后台在 `.teamtype/editor-v1` 记录尚未保存的文件、各次修改前的文件摘要和对应的 Automerge 版本。如果后台已收到两笔修改，编辑器只保存了第一笔，后台就从第一笔所在的版本合并后续磁盘修改。确认最新版本已保存后，后台删除相应记录。直接请求同步写盘的脚本仍由后台写入文件。

每个项目首次出现待保存文件时，后台启动一个辅助进程。后台被强杀后，辅助进程把它读到的文件摘要和保存记录的校验值写入 `.teamtype/editor-exit-v1`。Linux 还用 inotify 记录文件写入和后台关闭文件句柄的顺序，区分强杀前的保存和强杀后的离线写入。重启时最多等待 2 秒读取这份记录。

最后一个编辑器关闭文件、连接中断或后台重启时，后台先核对保存记录，再扫描磁盘。工作文件还停在旧版本时，后台写回已经提交的新内容。工作文件另有修改时，后台用 Automerge 的 `isolate` 从最后确认的版本导入修改，再用 `integrate` 合并。这样可以保留离线撤销，也能保留两个人独立输入的相同文字。辅助进程也被杀、文件在读取前又被覆盖或记录损坏时，后台可能无法确定最后保存的版本，详见[测试记录](TEST-RESULTS.md#仍需注意的情况)。

每次提交都要等待磁盘同步。生产磁盘上的写入延迟、内存峰值和长期运行表现尚未测量。项目里的外部程序如果和编辑器同时写同一文件，仍有覆盖风险。首次升级前和回退前，先停止项目并备份整个项目，包括 `.teamtype`。

## 加入和重连

首次加入失败后，修复版会间隔 2、4、8 秒重试，每次连接最多等待 12 秒。默认使用 Iroh 的 DNS、Pkarr HTTP 查询和局域网发现。设置 `TEAMTYPE_LOCAL_DISCOVERY=0` 可关闭局域网发现。指定 `iroh_dns_domain` 或 `iroh_pkarr_relay` 后，后台也会关闭局域网发现。官方 0.9.3 只使用 DNS。修复版共享端会在后台核对 DNS 返回的地址是否匹配当前节点，最多等 14 秒。配套 `teamtype-admin` 的 `create`、`code` 和 `reset-code` 会等这次核对。超时后仍输出共享码，并在标准错误中提示地址尚未确认。

有本地历史的项目可以先离线编辑，后台会继续重连。`.teamtype/peer-route-v1` 保存上次连接成功的节点地址，`.teamtype/udp-ports-v1` 保存本机端口。只有节点身份匹配时才复用这些记录。端口已占用时 Iroh 会另选端口。`reset-code` 更换 `.teamtype/key`，保留 `.teamtype/doc`、待恢复的修改和请求回执。

## 内存修复版 memory-v2

`teamtype --version` 包含 `memory-v2`。启动和日志恢复按批加载，每批最多 393216 个 Automerge 操作、256 条修改或 1 MiB 未压缩增量。单条修改超过预算时单独加载。大批量回放后，程序释放旧文档，重新载入紧凑快照，并核对历史哈希。每累计 1 MiB 增量或 512 次提交，约 1 秒后生成完整快照。低频编辑从第一笔修改起最多等 10 分钟。正常退出时也会合并剩余增量。快照保留编辑历史。

用 `python3 durable/memory-test.py --checkpoint` 验证运行中生成快照和强制重启。用 `python3 durable/memory-test.py --baseline /path/to/previous-durable/teamtype --changes 24 --kib 64` 对比同一份历史的启动峰值。基准程序使用上一个支持 `replaceOnce` 的持久化版本。

### 8 GiB 服务器的可选总量限制

在支持 cgroup v2 且向用户服务开放 memory 控制器的机器上，`teamtype.slice` 让所有 `share` 项目共用 5 GiB 内存回收阈值、6 GiB 内存硬上限、4 GiB 交换空间上限。内核无法回收足够内存时可能终止组内进程。每个项目在 120 秒内最多启动 4 次。单个大操作和完整快照仍可能需要较多内存。

在下文定义 `tt_systemctl` 后，可由管理员安装以下两份配置。已运行的服务在各自下次重启时加入该组。回退时移除这两份文件，重新加载用户配置并在维护时重启对应项目。

```bash
install -Dm644 durable/teamtype.slice /etc/systemd/user/teamtype.slice
install -Dm644 durable/memory.conf /etc/systemd/user/teamtype-share@.service.d/80-memory.conf
tt_systemctl daemon-reload
tt_systemctl show teamtype.slice -p MemoryHigh -p MemoryMax -p MemorySwapMax
```

## 从源码构建

补丁基于 [Teamtype 0.9.3 源码](https://github.com/teamtype/teamtype/tree/009c1931a783fd4653246dc20c6225a272777ce0)，沿用 AGPL-3.0-or-later。`build.sh` 校验源码包 SHA-256，应用 `teamtype.patch`，执行 Rust 测试，生成 x86-64 Linux 静态程序。脚本使用临时构建目录，默认输出到仓库的 `bin/durable/`。

本次构建使用 Rust 1.93.1、`x86_64-unknown-linux-musl` 标准库、musl-gcc、Node.js 22、npm、Python 3、`patch` 和 GNU 常用工具。以下命令从仓库根目录执行。

```sh
./durable/build.sh
(cd bin/durable && sha256sum -c SHA256SUMS)
python3 durable/verify.py
```

`UPSTREAM_ARCHIVE` 可指定本地源码压缩包，`BUILD_EDITOR=1` 供开发者本地验证扩展源码。`CARGO_TARGET_DIR` 可指定绝对路径来复用编译缓存。构建脚本不会安装程序。`verify.py` 只在临时目录里启动测试节点。测试启动 `share` 时使用 Teamtype 自带的 Iroh 网络发现服务。

混合版本测试需要 `PATH` 中的官方 `teamtype` 0.9.3，也可用 `--stock` 指定绝对路径。每组测试创建新的项目和连接地址。`--mixed` 指定运行修复版的接收端，`--kill` 使用 SIGKILL，默认使用 SIGINT。可选的 `CHECK_AUTOMERGE` 会比较两端写入测试文件的操作哈希。

```sh
deps=$(mktemp -d)
npm install --prefix "$deps" --ignore-scripts --no-save @automerge/automerge@3.6.0
export CHECK_AUTOMERGE=1 NODE_PATH="$deps/node_modules"
python3 durable/verify.py --mixed share
python3 durable/verify.py --mixed share --kill
python3 durable/verify.py --mixed join
python3 durable/verify.py --mixed join --kill
python3 durable/verify.py --upgrade
```

官方 0.9.3 在退出时偶尔会在 `watcher.rs:64` 报 `SendError`。测试会单独打印官方节点清理阶段的这条错误。修复版退出异常会导致测试失败。

`editor-events.cjs` 模拟回调交错。要验证真实 VS Code 窗口中的输入、双文件同步、请求重试和自动保存，可用 Linux 桌面版的 `code` 可执行文件运行以下测试。测试会解包 VSIX，使用临时用户配置、扩展目录和项目。有 `xvfb-run` 时会使用虚拟显示器。本次测试用的是 VS Code 1.106.3。

```sh
python3 durable/editor-smoke.py /path/to/VSCode-linux-x64/code
```

## 从旧版升级服务器

`v0.1.4_beta` 提供 Linux 运行包，仓库的安装脚本和自动更新均使用 [utf8-coding/utf8coding-fix](https://github.com/utf8-coding/utf8coding-fix/releases/tag/v0.1.4_beta)。现有成员可以继续使用官方 0.9.3 和现有 VS Code 扩展。

在服务器上保留 `/usr/local/bin/teamtype` 和原更新脚本的备份。以 root 身份在本仓库根目录执行以下命令。`deploy/install-teamtype` 在替换前校验下载包和版本。已有进程继续运行，直至管理员逐个重启服务。

```bash
set -euo pipefail
uid_tt=$(id -u tt)
tt_systemctl() {
    runuser -u tt -- env XDG_RUNTIME_DIR="/run/user/$uid_tt" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid_tt/bus" systemctl --user "$@"
}
backup=$(mktemp -d /root/teamtype-backup-XXXXXXXX)
cp -a /usr/local/bin/teamtype /usr/local/bin/teamtype-update-check "$backup/"
install -m755 deploy/teamtype-update-check /usr/local/bin/teamtype-update-check
bash deploy/install-teamtype
```

对于每个原本正在运行的项目，将下方的 `example` 替换为实际项目名。先记录原共享码，等当前编辑保存后再切换。若安装过早期独立路径的 `90-durable.conf`，先核对 `ExecStart` 并移走该配置，让服务使用 `/usr/local/bin/teamtype`。

```bash
project=example
unit="teamtype-share@$project.service"
directory="/home/tt/teamtype_share/$project"
tt_systemctl stop "$unit"
cp -a -- "$directory" "$backup/"
tt_systemctl daemon-reload
tt_systemctl start "$unit"
tt_systemctl show "$unit" -p ActiveState -p ExecStart -p Slice
```

核对原共享码、文件内容和连接后再切换下一个项目。项目目录、`restarttt`、忽略规则及 `tt-prune.sh` 沿用原配置。若项目含 Git 远端且需要保留历史，在用户服务的 `[Service]` 中设 `Environment=TEAMTYPE_PERSIST=1`。默认沿用上游临时历史模式。

## 回退

正常停止已切换的服务。若有 `.teamtype/pending-v1`，用本版完成恢复后再正常停止。还原备份中的两个可执行文件并依次启动项目，保留最新的工作文件、`.teamtype/doc` 和密钥。官方 0.9.3 可读取完成的历史，但不处理待恢复日志和请求记录。脚本使用固定 ID 重试的方法见[编辑指南](../skill/teamtype-edit/references/edit.md)。
