# Docker 与多服务环境部署

第八篇可以在一个进程里跑完三笔调查。现在关闭 API 后，已受理的任务仍应保存在数据库里。另一个进程需要能找到这些任务，用相同版本的规则继续处理。先明确四个服务在哪里运行，再决定怎样打包。

## 读懂这四个服务

| 服务 | 进程职责 | 出问题先看什么 |
|---|---|---|
| api | 接收、查询、取消、审批 | 端口是否可达，数据库是否就绪 |
| worker | 轮询任务，领取、续租、保存结果 | 有没有积压、租期是否足够、Redis 是否连通 |
| db | PostgreSQL 保存任务、证据、幂等键和回执 | 持久卷、数据库连接、事务与锁 |
| cache | Redis 保存短期选择缓存和限流计数 | 连接、键的过期时间、租户范围 |

API 和 Worker 共用一个镜像。进程启动时用 `LAB_ROLE` 选择入口。只有 API 对宿主机的回环地址公开 8019 端口。容器之间通过服务名 db 和 cache 通信。把数据库地址写成 localhost，会让容器尝试连接自己。

### 先看配置，再看镜像

<<< @/../examples/compose.yaml [compose.yaml]

`x-app` 保存两种应用容器的共同配置。`<<: *app` 引入这组配置，environment 再合并共享的连接参数。服务健康检查让 API 先等数据库能接收连接，Worker 再等 API 完成建表和 Redis 可以响应。依赖服务以后的宕机仍需应用处理。

数据库名、用户名和口令全部是公开练习值，只能用于这个隔离的本地数据集。不要将这份文件用于真实部署。持久卷可以让容器重建后继续读到旧任务，但不能代替备份和恢复演练。

::: details 展开镜像构建文件
<<< @/../examples/production/Dockerfile [production/Dockerfile]
:::

构建上下文是示例工程根目录，构建文件在 production 子目录。先复制锁定的依赖再复制源码，修改业务代码时就有机会复用依赖层。专用的 `Dockerfile.dockerignore` 限制构建上下文，避免把个人练习目录、虚拟环境和本地任务库一起发给构建器。创建自有镜像前仍要审查被复制的源文件。

## 无需 Docker 的第一项检查

在 PyCharm 打开下载包最外层的 document-workshop 工程，运行 `production_labs/p21_compose.py`。脚本通过自身所在目录找到 compose.yaml。它检查服务名称、角色、端口和启动条件。

<<< @/../examples/production_labs/p21_compose.py [production_labs/p21_compose.py]

```text
服务 ['api', 'cache', 'db', 'worker']
只对本机开放 API
```

这次通过仅说明必要字段存在。YAML 可解析、Compose 配置正确、镜像可构建、服务能对外完成调查，是四个不同的验收点。

## 可选实验，启动完整本机环境

安装并启动支持 Compose V2 的 Docker 引擎，确认 8019 没被前面本机运行的 API 占用。第一次构建需要访问镜像仓库和 Python 包源。若 PyCharm 已启用 Docker 集成，可以打开 compose.yaml 的运行配置，选择全部服务并启动。首次使用选择构建镜像。

若 IDE 没有该入口，在 PyCharm 的 Terminal 中确认当前目录包含 compose.yaml，再运行下面三行。API 和 Worker 使用同一镜像，第一步只构建一次。

```bash
docker compose config --quiet
docker compose build api
docker compose up -d --no-build --wait --wait-timeout 120
```

服务就绪后，回到 PyCharm 右键运行根目录的 `verify_stack.py`。它会通过本机 HTTP 发起调查，等待查询结果并验证两次审批只有一份回执。结束时在 IDE 停止该项目，或在同一目录运行 `docker compose down`，保留练习数据卷。重复演练请使用新的任务键。

::: details 自测 · 为什么 API 正常返回 202，任务却一直是 QUEUED？
API 已能将任务写入数据库。还要确认 Worker 已启动、连接的是同一个数据库、角色配置正确、没有长时间停在其他任务上。检查 Worker 日志和最老待领取任务的等待时间。
:::

::: details 面试追问 · 可以让每个进程启动时都修改数据库表吗？
练习由单个 API 初始化表。多实例部署时应把迁移独立成受控步骤，验证新旧程序在发布窗口都能使用目标表结构。建表成功不代表已经完成旧数据迁移。
:::

## 自己动手

复制一份配置到内存，模拟误把 Redis 端口开放给宿主。先在本地检查中发现问题，不实际启动这个错误配置。

::: details 展开参考解法与验收结果
在主程序的 file 定义后加入以下代码，不会改写文件。

```python
config = yaml.safe_load(file.read_text(encoding="utf-8"))
config["services"]["cache"]["ports"] = ["6379:6379"]
try:
    check(config)
except AssertionError:
    print("配置不符合练习的端口约束")
```

输出提示即为预期。练习使用 assert 做测试，线上鉴权和配置拒绝应使用在优化模式下仍然生效的显式校验。
:::

**部署、发布与生产实战** · [本篇目录](../catalog#production) · [实验环境与复现](../reference#production)

延伸阅读 · [Compose 启动依赖与健康检查](https://docs.docker.com/compose/how-tos/startup-order/) · [构建上下文与忽略文件](https://docs.docker.com/build/building/context/) · [Compose 数据卷](https://docs.docker.com/reference/compose-file/volumes/) · [启动参数](https://docs.docker.com/reference/cli/docker/compose/up/)
