# Teamtype 管理员

```mermaid
flowchart TB
    cli["管理员电脑运行<br/>ssh -T teamtype-admin &lt;CMD&gt; [ARGS...]"]
    cli --> list["list<br/>列出项目"]
    cli --> create["create &lt;PROJECT&gt;<br/>建项目并启动同步"]
    cli --> get["code &lt;PROJECT&gt;<br/>查看当前共享码"]
    cli --> restart["restarttt [&lt;PROJECT&gt;]<br/>重启单个或全部运行中项目"]
    cli --> rename["rename &lt;OLD&gt; &lt;NEW&gt;<br/>改名，保留原共享码"]
    cli --> reset["reset-code &lt;PROJECT&gt;<br/>保留文件，换新共享码"]
    cli --> delete["delete &lt;PROJECT&gt;<br/>停服并移至 .trash/"]
    create --> share["私密交付 peer=&lt;PEER_ADDRESS&gt;"]
    get --> share
    reset --> join["发新码，成员从空目录重加"]
```
