# Teamtype 测试记录 · 2026-12-24

## 本地源码修复后的复测

Linux 测试使用 `v0.1.4_beta` 的源码，Windows 测试使用 `v0.1.5_alpha` 的源码。`durable/teamtype.patch` 应用到上游 0.9.3 后，20 个文件与 Linux 标签对应的源码逐字节一致。测试只用临时项目，修改版扩展只在本地编译。

| 场景 | 修复后观察到的结果 |
| --- | --- |
| 桌面版 VS Code 1.106.3 | 官方 0.8.2 和本地源码编译的扩展分别通过 12 项测试，包括撤销、粘贴、快速输入、外部保存和清空文件。清空只发送 1 次编辑，磁盘与编辑器均为空，未保存标记消失 |
| 连续输入 160 个字符 | 两个扩展各运行 5 轮，每组 3 轮记录通信、2 轮直接连接。10 轮都保留了全部 161 个字符，后台未退出 |
| 延迟 750 毫秒 | 两个扩展的编辑器和磁盘都只保留 `seed!`，没有回传编辑。官方扩展的 10 种文件名也全部通过 |
| 编辑器事件模拟 | 本地扩展通过跨文档交错、光标和打开缓慢等检查。连续拒绝两次后，首笔编辑沿用原操作 ID，后台最终按顺序接收 `abc` |
| 文件与恢复 | 启用独立的 Automerge 检查后，`content-tests.py` 的 25 项测试全部通过。清空时并发写入的 `OFFLINE` 通知到编辑器，随后输入 `!`，强杀重启后仍是 `OFFLINE!` |
| 保存后立即强杀 | Linux 上用普通保存、临时文件替换和独立离线输入各测 30 轮。90 轮全部符合预期。重启时工作文件同样是 `external\nanchor!\n`，编辑器已保存的那组保留一个 `!`，离线独立输入的那组保留两个。独立读取 Automerge 确认前者有一个最新版本，后者有两个并发版本 |
| 只保存了第一笔 | 后台依次收到 `anchor!`、`anchor?!`，编辑器只保存了 `anchor!`。用户离线撤销 `!` 后恢复成 `anchor?`，独立输入 `?` 后恢复成 `anchor??!`，离线添加首行后恢复成 `external\nanchor?!`。Linux 和 Wine 下的 Windows 均通过，原请求重试返回 `already_applied` |
| 恢复再次中断 | 两个文件都有修改，安装第一个文件后再中断，重启保留第二个文件上的两笔相同输入。Linux 上暂停辅助进程直到离线写入完成，普通写入和原子替换都保留两份独立输入。暂停到重启后，后台在等待超时后从本地历史和磁盘恢复了两处不同的修改 |
| 重设共享码 | 旧管理脚本在强杀后换码会丢掉已确认、尚未写回工作文件的 `!`。修复后换码保留 `anchor!`，原请求重试返回 `already_applied`。模拟启动失败后仍可取回旧码 |
| 首次加入和重连 | 两个修复版节点连续三次从启动加入到读到文件分别用时 3.46、2.52、2.89 秒。两端强杀后把 DNS 和 Pkarr 地址改成不可用的地址，加入端先离线编辑，再用缓存地址连上重启的共享端。双方正文一致，原共享码和请求回执保留 |
| Automerge 历史 | `check-recovery.cjs` 独立加载三份历史，确认所有已提交变更的哈希仍在，按旧版本可读回原文和已确认文本，两个分支分别保留 `anchor!` 和离线添加的 `external`。另测两人独立插入相同文字，两份都保留 |
| 三个离线分支 | 每个分支提交 40 笔修改，每笔用原 ID 重试一次，每 10 笔强杀一次。12 次重启后用三种顺序合并，正文一致，保留 120 个原始变更哈希和三份独立插入的相同文字 |
| 其他测试 | Linux 92 项 Rust 测试、Wine 10 下 Windows 79 项 Rust 测试、ARM64 在 QEMU 下的中断恢复、8 项同步检查、11 项运维测试和 15 种 Agent 通信场景通过。Windows 分别作为共享端和加入端与 Linux 同步，双向编辑、离线恢复和二进制文件增删改名均通过 |

### 仍需注意的情况

- 如果编辑器刚写完文件，后台和辅助进程都没有读到这次保存，离线程序又覆盖了文件，恢复时仍可能重复插入。暂停辅助进程、保存 `anchor!`、强杀后台、离线添加首行，再恢复辅助进程，可以得到 `external\nanchor!!\n`。Linux 的 inotify 记录写入顺序，无法恢复被覆盖的字节。辅助进程也被杀或退出记录损坏时，若独立输入后整个文件恰好与已知版本相同，也可能少算一笔输入。Windows 使用管道通知退出，没有 Linux 的文件事件顺序检查。
- 官方扩展自身的跨文档事件和旧光标位置问题仍可用它原来的 JavaScript 模拟出来。上述桌面测试通过的范围限于列出的场景。修改版只在本地编译测试。
- 官方 0.9.3 加入端只查 DNS，首次查询失败就退出。固定等待 5 秒的测试曾失败。改为等待共享端核对 DNS 后，正常重启和强杀重启各通过一轮，两端 Automerge 变更哈希一致。三个节点的混合版本测试也通过了，退出时有一个官方节点在 `watcher.rs` 报错。共享端查到地址不能保证其他网络里的 DNS 已更新。

运行 `content-tests.py` 时，设置 `CHECK_AUTOMERGE=1` 和指向含 `@automerge/automerge@3.6.0` 的 `node_modules` 的 `NODE_PATH`，即可额外验证恢复前后的操作历史。依赖安装命令见 [构建说明](README.md#从源码构建)。

## 修复前的基准

以下结果来自已发布的 Linux `0.1.2_beta`、官方扩展 `0.8.2` 和当时的本地扩展。表格保留原始失败样例，供对照复测。

## 编辑和同步

| 场景 | 观察结果 | 复现入口 |
| --- | --- | --- |
| 连续输入 | 在只有一个字符的文件开头连续输入 160 个数字。10 轮中 5 轮后台退出，5 轮恢复后的磁盘内容都和编辑器里的完整文本不同 | `editor-smoke.py --typing 160`，加 `--direct` 可直接连接正式程序 |
| 延迟编辑通知 | 另一个客户端只把 `seed` 改成 `seed!` 一次。把本机后台发往插件的编辑通知延迟 750 毫秒，官方插件回传了 32 或 33 次编辑，5 个字符变成 165 或 170 个。本地修复版仍是 5 个 | `editor-smoke.py --matrix --lag-ms 750` |
| 文件名 | 10 个用例里，普通文件名、中文和空格通过。包含 `#`、`?`、`%25`、`+`、`&`、逗号或单引号的 7 个用例在官方插件中出现重复写入。本地修复版 10 项通过 | `editor-smoke.py --filenames` |
| 同时编辑两个文档 | 用官方扩展的实际 JS 模拟事件，A 收到远端编辑时，B 恰好被编辑成相同内容。插件漏发了 B 的输入，又把 A 的远端编辑回传了一次 | `editor-events.cjs`，`cross-file` |
| 外部保存 | 文件刚在外部保存就用编辑器打开，或保持打开期间由另一个程序写入，编辑器发送 `close` 后新内容被覆盖。文件在外部被删除，关闭时又被创建 | `sync-stress.py`，本地三项失败。删除后重建是已有行为 |
| 二进制数据 | 模拟编辑器按文本解码非 UTF-8 文件，发送 `open` 后文件头的 `ff fe` 变成两个替代字符。没有发送编辑请求 | `content-tests.py`，`test_binary_open_as_text` |
| 清空文件 | 官方插件把文件写空后仍显示未保存。本地修复版通过 | `editor-smoke.py --matrix` |
| 光标 | 文本事件还在排队时，两个版本都能用旧行长转换新光标位置，并抛出异常 | `editor-events.cjs --faults` |
| 本地扩展的等待和拒绝处理 | 模拟一个文件的 `open` 一直没有回复，另一个文件的输入也无法提交。模拟第一次编辑被拒绝，后两次请求沿用未被接受的文本计算摘要，连续被拒绝 | `editor-events.cjs --faults`，模拟传输 |

快速输入使用 VS Code 1.106.3 桌面版和真实 `teamtype client`。每一轮都使用新目录、新进程和新的 VS Code 用户配置。下表中的次数仅代表本次运行。

| 插件 | 记录本机通信时的崩溃次数 | 直接连接时的崩溃次数 |
| --- | ---: | ---: |
| 官方 0.8.2 | 1 / 3 | 1 / 2 |
| 本地修复版 | 3 / 3 | 0 / 2 |

后台在 `crates/teamtype/src/durable.rs:463` 发现文件在准备写入后又变了，`daemon.rs:190` 随即抛出 `file changed during installation, recover from journal`。4 轮能查看通信记录的崩溃中，重启后已收到成功回复的前缀都还在。直接连接时崩溃的那一轮，恢复后只剩 37 个字符。仍在编辑器里的文字不能算作已保存。另有一轮内容正确，退出时清理图形缓存失败，按内容正确、后台未崩溃计。

文件名问题能直接从消息里看见。打开 `hash#mark.txt` 时，VS Code 发来 `hash%23mark.txt`，Linux 后台发回 `hash#mark.txt`。`crates/teamtype/src/path.rs:30` 直接拼接文件地址，插件按地址逐字匹配。官方插件随后把从磁盘加载的变化作为本地编辑再次发送。延迟测试只延迟本机的编辑通知，网络传输没有人为延迟。

## 技能、安装和维护

| 场景 | 观察结果 | 复现入口 |
| --- | --- | --- |
| 已完成请求的目标文件被删 | 脚本先读文件，返回 `unreadable_file`。直接重发相同请求，后台返回 `already_applied`，文件保持删除 | `content-tests.py`，`test_retry_after_file_removed` |
| 客户端回复格式异常 | 15 种模拟回复中，13 种按预期处理。收到 JSON 数组或 `error: null` 时，脚本抛出未捕获的 `AttributeError` | `protocol-tests.py` |
| 服务器首次部署 | `deploy/bootstrap:35` 只接受纯数字版本。Ubuntu 22.04 临时容器用已发布的 Beta 程序测试时在此退出，用官方 0.9.3 通过。容器中替代了服务管理命令，独立验证了测试公钥 | `ops-tests.py` 单独执行脚本里的版本检查 |
| 从旧版迁移 | `deploy/teamtype-update-check:174` 按版本数字比较，把 0.9.3 视为比 0.1.2_beta 更新。只替换更新器不会迁移旧程序 | `ops-tests.py`，`test_migration_from_official` |
| 内存保护 | 模拟项目目录里只剩 `teamtype client`，`deploy/teamtype-memory-guard:308` 仍判定共享服务在运行 | `ops-tests.py`，`test_client_alone_does_not_count_as_share` |

## 此前版本已通过的检查

- Linux x86-64 的 91 项 Rust 测试和 Windows x64 的 78 项 Rust 测试。Windows 使用 Wine 10，Linux ARM64 使用 QEMU。ARM64 另跑了强制退出、重试、存储失败和空文件恢复。
- 两个随机种子共 2,200 次编辑，逐次比较磁盘字节，覆盖中文、表情、组合字符、换行、增删替换、重试和重启。另测 80 个不同操作 ID，每个并发发送两次，强制退出后再次重试。
- 三节点分别测试全员 Beta、Beta 共享端配两个官方 0.9.3 加入端。每组轮流写入三个文件 12 轮，普通保存和原子替换交替执行。两人在同一位置独立输入相同文字时，最后保留两份。
- 两端断开后分别编辑同一文件不同位置，重连后两处都保留。4 MiB 二进制文件跨节点传输、空文件、嵌套目录、改名删除、文本与二进制互转通过。另测了 8 MiB 二进制文件和 240 个文本文件的本地重启。
- 在临时目录启动真实 `share` 进程，模拟 `systemctl` 的启停和启用状态。项目创建、重启、改名、共享码重置、移到回收站和模拟启动失败后的恢复通过。更新器跳过 Canary、拒绝损坏下载、重启失败后恢复旧程序均通过。
- 官方 0.9.3 和 Beta 互相切换后，项目身份及离线修改保留。Windows 和 Linux 双向同步、Windows Python 技能读写和操作 ID 重试通过。

## 此前版本的连接失败记录

混合版本测试中，Beta 作为加入端的两次中断恢复通过。Beta 作为共享端时，正常停止和强制退出后各有一次等待重连超时。保留日志的复测被停止，其中一份记录显示网络发现服务没有返回地址。Windows 加入 Linux 的测试，首次等 5 秒出现同类错误，另一次等 12 秒通过。需要分别观察地址发现和连接后的数据同步。官方 0.9.3 有时在停止时报告 `watcher.rs:64` 的 `SendError`。

## 复测

在仓库根目录执行。`BETA` 指向待测的 Linux 程序，`STOCK` 指向官方 0.9.3。脚本创建临时项目，联网用例需要 Iroh 能发现临时节点。复测本地改动时，请使用从当前补丁编译的程序。

```bash
python3 durable/content-tests.py --binary "$BETA" --steps 250
python3 durable/content-tests.py --binary "$BETA" --steps 300 --seed 20261224 Contents.test_random_edits_crash_and_replay
python3 durable/sync-stress.py --binary "$BETA" --rounds 20
python3 durable/sync-stress.py --binary "$BETA" --guests "$BETA"
python3 durable/sync-stress.py --binary "$BETA" --guests "$STOCK"
python3 durable/sync-stress.py --binary "$BETA" --offline
python3 durable/sync-stress.py --binary "$BETA" --cached-reconnect
python3 durable/protocol-tests.py
python3 durable/ops-tests.py --binary "$BETA"
```

`CODE` 使用桌面版 VS Code 可执行文件。`EXT` 是包含 `package.json` 和 `out/extension.js` 的扩展目录。用官方 0.8.2 和本地编译版分别运行。无显示器时可使用 `xvfb-run`。代理只记录临时文档的路径、消息类型和请求编号等元数据。`--direct` 直接运行 `teamtype client`。

```bash
node durable/editor-events.cjs "$EXT/out/extension.js"
node durable/editor-events.cjs "$EXT/out/extension.js" --faults
python3 durable/editor-smoke.py "$CODE" --binary "$BETA" --extension "$EXT" --matrix
python3 durable/editor-smoke.py "$CODE" --binary "$BETA" --extension "$EXT" --filenames
python3 durable/editor-smoke.py "$CODE" --binary "$BETA" --extension "$EXT" --matrix --lag-ms 750
python3 durable/editor-smoke.py "$CODE" --binary "$BETA" --extension "$EXT" --typing 160
python3 durable/editor-smoke.py "$CODE" --binary "$BETA" --extension "$EXT" --typing 160 --direct
```
