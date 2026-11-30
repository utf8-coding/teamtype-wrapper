# Agent 编辑论文

```mermaid
flowchart TB
    join["用项目共享码在本机运行 teamtype join<br/>等论文同步完成，保持进程运行"]
    skill["Agent 加载 teamtype-edit 技能<br/>运行技能目录里的 scripts/teamtype_wrapper.py<br/>把 --root 指向本地项目"]
    read["read_file(path)<br/>读取本地副本，例如 main.tex"]
    prepare["从刚读到的内容里选一段唯一匹配的原文<br/>准备替换后的文字"]
    edit["edit_file(path, old_text, new_text)<br/>把替换请求交给脚本"]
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
