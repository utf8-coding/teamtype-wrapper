# Teamtype 成员

```mermaid
flowchart LR
    install["安装 Linux Beta 或 Windows Alpha<br/>沿用现有 VS Code 扩展"]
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
