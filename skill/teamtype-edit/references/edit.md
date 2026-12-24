# 用 Teamtype 编辑协作文件

多人协作时，通过技能目录里的 `scripts/teamtype_wrapper.py` 读取文件并提交修改，避免覆盖别人的实时编辑。如果 agent 环境支持用规则保护论文文件，沿用已有规则。缺少规则且环境支持时，创建本地保护配置，并把它的路径加入项目的 Teamtype 忽略规则。

前置条件：

- 本地项目目录已经运行 `teamtype join`，且同步进程仍在运行（目录里存在 `.teamtype/socket`）。
- 脚本兼容 Teamtype 0.9.3、Linux 0.1.4_beta 和 Windows 0.1.5_alpha，也支持旧版 Beta 和 Canary。脚本可以从 `PATH` 查找 Teamtype，也可用 `--teamtype /path/to/teamtype` 指定可执行文件。Windows 端使用 Python 3.13 验证过，命令中的 `python3` 可换成 `py -3`。在 PowerShell 中通过管道传递中文 JSON 时，把 `$OutputEncoding` 设为 `[System.Text.UTF8Encoding]::new($false)`。
- 只支持修改已有普通文本文件（UTF-8 编码、LF 换行、不超过 2 MiB），不能读写 `.git`、`.teamtype`、`.ethersync` 内部文件。需要新建/删除文件或改二进制文件时，先告知用户。删除或改名文件前，让所有 peer 关闭该文件；残留空目录用项目根目录的 `./tt-prune.sh --delete` 清理。
- 缺少前置条件时，指出缺少的文件、进程或版本。需要先加入项目时，读[成员指南](user.md)。

## 读文件

先把 `skill_dir` 设为本技能的实际安装目录，把 `project_dir` 设为用户的本地同步目录。

```sh
python3 "$skill_dir/scripts/teamtype_wrapper.py" --root "$project_dir" read_file main.tex
```

`path` 填相对项目根目录的路径，返回的 `content` 是本地同步副本的当前内容。

## 修改文本

先读文件，从刚读到的内容里挑一段在全文唯一匹配的原文，通过标准输入传 JSON（换行写成 `\n`）：

```sh
python3 "$skill_dir/scripts/teamtype_wrapper.py" --root "$project_dir" edit_file <<'JSON'
{"path":"main.tex","old_text":"需要替换的原文","new_text":"修改后的文字"}
JSON
```

## 让同一次修改可以安全重试

本地 daemon 是修复版（`durable-v1`）且启用了持久化时，给每次修改生成一个 UUID，并在首次发送前保存整份 JSON。重试时向原项目的同一个节点重发原 JSON。下面的 ID 仅用于演示。

```json
{"path":"main.tex","old_text":"原文","new_text":"原文加一句话","operation_id":"306b3ed0-c54b-43d8-b1ba-3cee62bd3195"}
```

两次有意修改即使文字相同，也要用不同 ID。操作记录只保存在提交请求的节点上。只升级服务器上的 `share`、本地仍使用官方 0.9.3 `join` 时，本地请求继续使用 `path`、`old_text`、`new_text` 三个字段。

## 按返回结果处理

- `applied`：本地 Teamtype 已确认修改。需要确认同步时，核对另一个副本的内容。
- `already_applied` 表示该节点已执行过同一请求。即使其他人后来又改了文件，也不会再执行一次。
- `unchanged` 表示 `old_text` 和 `new_text` 完全相同，文件内容未变。
- `applied_with_concurrent_changes`：修改已提交，但同一时刻收到了别人的编辑。重新 `read_file` 核对最终文本。
- `text_not_found` / `ambiguous_match`：找不到原文或匹配到多处。重新 `read_file`，补足或调整上下文后再改。
- 收到 `result_unknown` 或连接中断时，带 ID 的请求可以向原节点重发原 JSON。对于没有 ID 的请求或 `applied_check_failed`，先用 `read_file` 核对结果。
