# Agent 编辑论文

```mermaid
flowchart LR
    join["前置：&lt;PROJECT_DIR&gt;<br/>运行 teamtype join"]
    read["read_file &lt;FILE&gt;<br/>读取本地副本"]
    edit["edit_file（stdin JSON）<br/>path / old_text / new_text"]
    match{"old_text 唯一匹配？"}
    rpc["JSON-RPC → teamtype client"]
    sync["更新副本并同步到服务器与成员"]
    retry["补足上下文重读"]
    check["重读核对结果"]

    join --> read --> edit --> match
    match -->|是| rpc --> sync
    match -->|未找到 / 多处匹配| retry --> read
    rpc -.->|并发冲突 / 结果不明| check --> read
```
