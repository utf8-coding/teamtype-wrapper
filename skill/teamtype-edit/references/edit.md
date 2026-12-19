# 用 Teamtype 编辑协作文件

多人协作时，通过技能目录里的 `scripts/teamtype_wrapper.py` 读取文件并提交修改，避免覆盖别人的实时编辑。如果 agent 环境支持用规则保护论文文件，沿用已有规则。缺少规则且环境支持时，创建本地保护配置，并把它的路径加入项目的 Teamtype 忽略规则。

前置条件：

- 本地项目目录已经运行 `teamtype join`，且同步进程仍在运行（目录里存在 `.teamtype/socket`）。
- 编辑需要 Teamtype 0.9.3。脚本可以从 `PATH` 查找 Teamtype，也可用 `--teamtype /path/to/teamtype` 指定可执行文件。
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

## 按返回结果处理

- `applied`：本地 Teamtype 已确认修改。需要确认同步时，核对另一个副本的内容。
- `unchanged`：`old_text` 和 `new_text` 完全相同，未发出修改。
- `applied_with_concurrent_changes`：修改已提交，但同一时刻收到了别人的编辑。重新 `read_file` 核对最终文本。
- `text_not_found` / `ambiguous_match`：找不到原文或匹配到多处。重新 `read_file`，补足或调整上下文后再改。
- `result_unknown` / `applied_check_failed` / 连接中断：先 `read_file` 看内容是否已生效，再决定要不要重试。
