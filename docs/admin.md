# Teamtype 管理员

```mermaid
flowchart TB
    admin["tt 管理员<br/>管理服务器 /home/tt/teamtype_share 下的项目"]
    cli["在管理员电脑运行<br/>ssh -T teamtype-admin 命令"]
    admin --> cli
    cli --> list["list<br/>查看项目"]
    cli --> create["create thesis<br/>创建项目、开始同步并输出共享码"]
    cli --> restart["restarttt thesis<br/>重启同步服务，沿用共享码"]
    cli --> rename["rename old-name new-name<br/>改项目名，成员继续用原共享码和本地目录"]
    cli --> get["code thesis<br/>再次查看共享码"]
    cli --> reset["reset-code thesis<br/>保留论文，重建同步身份"]
    cli --> delete["delete thesis<br/>停止同步，将项目移到 .trash"]
    create --> share["通过私密渠道交付完整的 peer=… 一行"]
    get --> share
    reset --> join["把新码发给继续协作的人<br/>请他们从新的本地目录加入"]
```
