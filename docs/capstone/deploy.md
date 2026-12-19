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

下载[示例包](/workshop.zip)，打开 `document-workshop/reconcile/compose.yaml`。先停止本机占用 8022 的开发服务。带 Docker 集成的 IDE 可以在配置文件旁运行全部服务，首次构建需要拉取镜像和 Python 依赖。没有 Docker 时，仍可完成[本机双进程联调](./integration)。

下方展示实际编排文件。注意 Python 的构建上下文是上一级目录，因为入口、依赖清单和 MCP 回环工具都位于那里。Java 只需要本模块源码。

<<< @/../examples/reconcile/compose.yaml [reconcile/compose.yaml]

如果 IDE 里没有 Compose 入口，可在 `reconcile` 目录的终端做相同操作。这里只涉及容器管理，Python 开发仍可在 PyCharm 中完成。

```bash
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 150
docker compose exec -T workbench python -X utf8 verify_reconcile_stack.py
```

配置里的口令是隔离教学环境使用的固定值，数据库和 Java 都不映射到宿主机端口。不要把这份配置直接复制到共享服务器。容器模式默认不开启真实模型，离线运行不会向模型供应商发送查询内容。

## 什么才算部署成功

1. [工作台](http://127.0.0.1:8022/)可以打开，能看到 7 笔种子订单。已有数据卷或自行导入后数量可能不同。
2. `verify_reconcile_stack.py` 返回 TX-10086 与 BZ-017，10:05 只引用旧版本，重复恢复只有一条复核意见。
3. 容器内还会运行 `rules.verify_pg()`，比较四个查询的向量结果。仅安装了扩展而实际没用到数据库，很容易被这一步发现。
4. 新建一条待复核任务，记住任务号。在 Docker 的服务列表重启工作台，再次打开「人工复核」，确认原任务仍可提交意见。

持久规则和任务记录保存在 SQLite，pgvector 在事务内对已过滤的片段建临时表，便于逐题对照。它没有建立长期共享的向量索引。数据量扩大后，应按租户与版本增量写入索引，设置更新失败时的回退和重建流程。

::: details 自测 · 本机能用，容器内 Java 总是 unknown，先看哪儿
在容器内 `127.0.0.1` 指向当前容器。工作台访问 Java 使用服务名 `ledger`。接着检查工作台是否生成快照、Java 是否挂载同一个卷、双方批次号是否一致。若界面只有空白，检查 `/static/vue.global.prod.js` 是否返回 200。仓库源码维护者需要先运行站点的打包脚本，下载包已包含本地 Vue 和许可证。
:::

## PyCharm 动手 · 增加一条部署后探针

保持服务运行，在 IDE 新建一个练习文件。先断言配置，再验证结果，避免只读健康页就宣布成功。

```python
import httpx

with httpx.Client(base_url="http://127.0.0.1:8022", trust_env=False, timeout=15) as api:
    cfg = api.get("/api/health").raise_for_status().json()
    assert cfg["business"] == "java" and cfg["mcp"]
    data = {"order": "REC-017", "at": "10:12"}
    reply = api.post("/api/investigate", json=data).raise_for_status().json()
    assert reply["status"] == "matched"
    print(reply["evidence"])
```

::: details 验收与停止
输出 `['TX-10086', 'BZ-017']`。只停止 Java 再运行，状态断言应失败。恢复后再测同一输入。完成后在 Docker 的项目管理界面停止这组服务，保留卷。下一次启动时检查原复核记录是否仍在。
:::

延伸阅读 · [Compose 启动与健康检查顺序](https://docs.docker.com/compose/how-tos/startup-order/) · [pgvector 的扩展和查询](https://github.com/pgvector/pgvector)

**项目交付与独立开发验收 · 29 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
