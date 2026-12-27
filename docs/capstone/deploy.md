# 使用 Docker Compose 部署项目

前面的实验能在一台开发机跑通。换到干净环境，需要解决三个问题，代码和依赖从哪里来，启动顺序如何安排，服务重启后复核意见是否还在。

## 看懂三个容器

| 服务 | 对外入口 | 持久化与职责 |
|---|---|---|
| `db` | 仅容器网络 | PostgreSQL 与 pgvector，执行向量相似度查询 |
| `workbench` | 本机 8022 | Python、静态 Vue、MCP 回环，写入 SQLite、检查点和教学快照 |
| `ledger` | 仅容器网络 8023 | Java 8 服务，按只读方式挂载相同数据卷 |

```text [启动顺序]
db 健康 → workbench 生成快照、启动 HTTP → ledger 读取快照
```

为什么让工作台先启动？Java 依赖它写出的快照。工作台自身的健康检查只确认 HTTP 服务已就绪。如果它要先成功访问 Java 才报告健康，就会形成循环等待。最后再运行一次真实调查验证整个业务链。

## 从哪份配置启动

[下载工程](/workshop.zip)的编排文件是 `document-workshop/reconcile/compose.yaml`。宿主机的 8022 端口由工作台使用。带 Docker 集成的 IDE 可识别这份文件，首次构建依赖容器运行时、镜像及 Python 依赖。没有 Docker 时，[本机双进程版本](./integration)也能展示调用链。

下方展示实际编排文件。注意 Python 的构建上下文是上一级目录，因为入口、依赖清单和 MCP 回环工具都位于那里。Java 只需要本模块源码。

<<< @/../examples/reconcile/compose.yaml [reconcile/compose.yaml]

::: details 可选的 Docker Compose 命令与检查范围

以下命令以 `reconcile` 为当前目录。第一行只检查配置，第二行构建和运行容器，第三行才检查业务请求。本次环境只有 Compose 命令行工具，已通过第一行并解析出三个服务，后两行未在容器环境运行。

```bash
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 150
docker compose exec -T workbench python -X utf8 verify_reconcile_stack.py
```

:::

配置里的口令是隔离教学环境使用的固定值，数据库和 Java 都不映射到宿主机端口。不要把这份配置直接复制到共享服务器。容器模式默认不开启真实模型，离线运行不会向模型供应商发送查询内容。

## 什么才算部署成功

| 检查 | 能证明的事 | 仍未证明的事 |
|---|---|---|
| 配置解析通过 | 服务、卷、依赖关系可以解析 | 镜像可构建、服务已启动 |
| [工作台](http://127.0.0.1:8022/)显示初始 7 笔 | 浏览器和基础 API 可通信 | Java 快照可读 |
| `verify_reconcile_stack.py` 取得 TX-10086 和 BZ-017 | 10:12 确实能从 Java 读到业务凭证 | 停机时是否误判 |
| 数据库验证返回四组相同结果 | 四次向量查询与本地排序一致 | 大规模索引的吞吐量 |
| 服务重启后原意见仍可导出 | 本轮运行的持久化路径有效 | 卷损坏后的灾备能力 |

持久规则和任务记录保存在 SQLite，pgvector 在事务内对已过滤的片段建临时表，便于逐题对照。它没有建立长期共享的向量索引。数据量扩大后，应按租户与版本增量写入索引，设置更新失败时的回退和重建流程。

::: details 本机能用，容器内 Java 总是 unknown，先看哪儿
在容器内 `127.0.0.1` 指向当前容器。工作台访问 Java 使用服务名 `ledger`。接着检查工作台是否生成快照、Java 是否挂载同一个卷、双方批次号是否一致。若界面只有空白，检查 `/static/vue.global.prod.js` 是否返回 200。仓库源码维护者需要先运行站点的打包脚本，下载包已包含本地 Vue 和许可证。
:::

## 停掉一个依赖以后，哪一条数据最值得看

这里有两份独立记录。第一份是已经复核的 REC-018，保存了 1 000 分差额和意见。第二份是 REC-017 在 10:20 的新调查。旧意见从工作台数据库读取，新调查需要 Java 读数。

| 本机进程实测 | 证据 | 结论 |
|---|---|---|
| Java 正常，回放 10:12 | TX-10086、BZ-017 | `matched` |
| 停止 Java，回放 10:20 | TX-10086 | `unknown`，差额为空，进入待复核 |
| 同端口、同快照重启 Java，再查 10:20 | TX-10086、BZ-017 | `matched` |
| 按原编号导出 REC-018 | 原两条凭证、差额和复核意见 | 与中断前的已复核记录逐项一致 |

`tests/test_reconcile_java.py` 对直连和经过 MCP 各执行一次上述中断。另一次本地浏览器联调连接了 FastAPI、MCP、JDK 8 和临时 PostgreSQL，四组向量查询一致。本机数据库是 PostgreSQL 16.2 和 pgvector 0.6.2。Compose 文件指定的是 PostgreSQL 17 镜像。这些记录不能代替容器网络、持久卷和镜像构建的验收。

在容器部署里，停止 `ledger` 后健康页仍可能正常。能暴露问题的是同一订单从两条证据变成一条，并且状态转成未知。恢复后还要按旧编号查复核记录。如果只看到一份新报告，就无法判断重启有没有丢掉历史。

延伸阅读 · [Compose 启动与健康检查顺序](https://docs.docker.com/compose/how-tos/startup-order/) · [pgvector 的扩展和查询](https://github.com/pgvector/pgvector)

**项目交付与独立开发验收 · 29 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
