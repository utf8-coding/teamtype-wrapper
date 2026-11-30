# Teamtype 成员

```mermaid
flowchart TB
    code["拿到项目共享码<br/>同项目的成员共用一行 peer=…"]
    install["安装 Teamtype 0.9.3<br/>用 VS Code 时安装 Teamtype 扩展"]
    config["新建空的本地项目目录<br/>把共享码保存为 .teamtype/config<br/>目录权限 700，文件权限 600"]
    join["在项目目录直接运行 teamtype join，不带参数<br/>从 .teamtype/config 读取共享地址，保持同步进程运行"]
    edit["用本地 VS Code 打开项目<br/>或让 agent 调用编辑脚本"]
    compile["用 LaTeX Workshop 和本地 TinyTeX 编译<br/>项目忽略规则匹配 LaTeX 中间文件"]
    code --> install --> config --> join --> edit --> compile
```
