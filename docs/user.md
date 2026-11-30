# Teamtype 成员

```mermaid
flowchart TB
    code["拿到项目共享码<br/>同项目成员共用 peer=&lt;PEER_ADDRESS&gt;"]
    install["安装 Teamtype 0.9.3<br/>用 VS Code 时安装 teamtype.teamtype 扩展"]
    config["新建空目录 &lt;PROJECT_DIR&gt;<br/>chmod 700 .teamtype · chmod 600 .teamtype/config"]
    join["在 &lt;PROJECT_DIR&gt; 运行 teamtype join（无参数）<br/>从 .teamtype/config 读取共享地址，保持运行"]
    edit["用本地 VS Code 打开 &lt;PROJECT_DIR&gt;<br/>或让 Agent 调用编辑脚本"]
    compile["用 LaTeX Workshop 和本地 TinyTeX 编译<br/>.teamtypeignore 忽略 LaTeX 中间文件"]
    code --> install --> config --> join --> edit --> compile
```
