# Teamtype 管理员

```mermaid
flowchart TB
    admin["tt 管理员<br/>管理服务器 /home/tt/teamtype_share/&lt;PROJECT&gt;/"]
    cli["在管理员电脑运行<br/>ssh -T teamtype-admin &lt;CMD&gt; [ARGS...]"]
    admin --> cli
    cli --> list["list<br/>查看项目"]
    cli --> create["create &lt;PROJECT&gt;<br/>创建项目、开始同步并输出共享码"]
    cli --> restart["restarttt [&lt;PROJECT&gt;]<br/>重启指定项目，省略参数则重启全部运行中项目"]
    cli --> rename["rename &lt;OLD&gt; &lt;NEW&gt;<br/>改项目名，成员继续用原共享码和本地目录"]
    cli --> get["code &lt;PROJECT&gt;<br/>再次查看共享码"]
    cli --> reset["reset-code &lt;PROJECT&gt;<br/>保留论文，重建同步身份"]
    cli --> delete["delete &lt;PROJECT&gt;<br/>停止同步，将项目移到 .trash/"]
    create --> share["通过私密渠道交付 peer=&lt;PEER_ADDRESS&gt;"]
    get --> share
    reset --> join["把新码发给继续协作的人<br/>请他们从新的本地目录加入"]
```
