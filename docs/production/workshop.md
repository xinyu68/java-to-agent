# 综合实战 · 可持续运行的企业级 AI 调查服务

> 调查 A17、T30、P40。A17 在原始投诉中出现两次。用户提交后关掉了页面，Worker 恰好在查完 A17 时中断。重新打开页面后，能否继续查看原任务，保留已经查到的证据，并且只签发一份复核回执？

[第八篇](../multi/workshop)已经能判断三笔订单。现在 API 接收提交后先返回任务号，页面随时可以按这个编号继续查询。先沿着 A17、T30、P40 看一次故障发生在哪一步。下面三个入口各自独立，复现时选其中一个就能走完流程。

## 三种运行方式，各自证明了什么

| 有什么条件 | 运行入口 | 实际验证什么 |
|---|---|---|
| 只有 PyCharm 和默认依赖 | `verify_production.py` | 临时 SQLite、FastAPI TestClient、实际 MCP、模拟时间和故障、内存追踪 |
| 想验证真实网络和进程 | API、Worker 分别运行，再启动 `verify_stack.py` | 本机 HTTP、两个独立进程、任务查询和重复审批 |
| 有 Docker 引擎 | 先按[第 21 章](./compose)启动服务，再运行 `verify_stack.py` | 容器中的 API 与 Worker、真实 PostgreSQL 和 Redis |

三条路径都使用合成数据。模型供应商是离线替身，主提供方故意报告限流，备用提供方选择第一个获准动作。不会调用付费接口。默认练习使用 fakeredis 的进程内实例，多个本机 Worker 要共享配额时必须连接同一个 Redis 服务。

## 一次提交，为什么会被领取两次

```http
POST /tasks HTTP/1.1
Content-Type: application/json
Idempotency-Key: case-01
X-Demo-Key: demo-a

{"orders":["A17","T30","P40","A17"],"minute":20}
```

第一个请求返回 202，响应含 task_id、status、version、attempt、results、receipts 和 trace_id。用 `GET /tasks/{task_id}` 查询，在真实并发环境中可能第一次就看到 RUNNING 或后续状态。请求响应丢失时，用相同身份、请求体和幂等键重发，仍然拿到同一个任务。

| 时间线 | 发生的动作 | 持久化结果 |
|---|---|---|
| 第一次提交 | 插入具有唯一键的任务行 | QUEUED，attempt 为 0 |
| Worker 第一次领取 | 写入租期和领取代次 | RUNNING，attempt 为 1 |
| A17 调查完成 | 确认超过普通条款的宽限期，保存后注入故障 | 已保存一条 review |
| 租期未满 | 其他消费者尝试领取 | 没有可领任务 |
| 推进测试时钟 31 秒 | 再次领取，跳过已保存的 A17 | attempt 为 2 |
| 调查 T30 和 P40 | 保留未知状态，核对预售例外 | review、unknown、presale |
| 人工复核 A17 | 同一批准操作提交两次 | SUCCEEDED，只有一份模拟回执 |

**SUCCEEDED 表示调查流程完成。** 它并不表示 T30 已到账。报表仍然显示该笔状态未知，等待后续补查。

## 首单保存后中断，接管时跳过 A17

`verify_production.py` 直接创建临时任务库，在 PyCharm 里可以独立运行。下面节选三行稳定输出，另有一条人为注入的失败事件和带随机 trace_id 的 JSON 记录。

```text
提交 QUEUED 同键复用，换参数 409，跨用户 404
完成顺序 ['A17', 'T30', 'P40'] ['review', 'unknown', 'presale']
接管 1 次，重复审批后回执 1 份，追踪到 3 笔调查
```

如果看到 ExceptionGroup，先检查它是否是第一次尝试中有意触发的异常。MCP 的异步任务组可能在退出时包装注入的连接错误。最终断言、已完成顺序和审批结果才是本次验证的判断依据。

::: details 展开完整验收脚本
<<< @/../examples/verify_production.py [verify_production.py]
:::

## API 和 Worker 分开后，用什么核对结果

`verify_stack.py` 只通过 HTTP 请求 API。它不直接调 Worker，也没有往数据库手填结果。下方是本机两个独立进程走完同一笔调查、提交两次审批后的输出。后面另有一行带随机追踪编号的任务摘要。

```text
API → Worker → 三单调查 → 审批通过，模拟回执 1 份
```

::: details 可选复现 · 在 PyCharm 分开运行两个进程

1. 保持同一个解压目录。右键运行 `main_production.py`。默认是 API，在本机 8019 端口启动并初始化任务表。打开浏览器访问 `http://127.0.0.1:8019/docs`。
2. 用 PyCharm 的 Run → Edit Configurations 复制这份 Python 运行配置，命名为 Worker。只在副本的环境变量里设置 `LAB_ROLE=worker`。保留原 API 进程，再启动副本。
3. 新开一个运行配置，右键运行 `verify_stack.py`。它每次生成新的幂等键，用本机 HTTP 查询任务并提交两次审批。
4. Worker 输出里的追踪编号与任务摘要相同。验收脚本已自动完成重复审批，结束后分别停止两个进程。

默认库在工程相对位置 `data/production-lab.db`。两个进程必须打开同一份工程。若同时启动了另一套 Compose 环境，先停止其中一套，避免争用端口或读到不同的任务库。

<<< @/../examples/verify_stack.py [verify_stack.py]

:::

## 三处决定结果的判断

### 一、提交事务和重复审批

身份由依赖注入提供。默认课堂身份 demo-a 可以和 demo-b 对照，客户端不能在请求体中声明 owner。任务表使用 `(owner, key)` 唯一约束，提交和入队在一次数据库写入中完成。相同键对应不同请求体时返回 409。唯一键能解决重复提交，但不保证每个操作都只执行一次。

审批有两次检查。第一次读取时必须已经是 WAITING_APPROVAL，才能基于完整结果计算回执。第二次写入时用条件更新检查任务仍处于该状态，防止和取消操作竞争。若请求到达时只有部分结果，不能利用随后变化的状态把旧快照批准掉。

::: details 展开 FastAPI 的提交、查询和决策接口
<<< @/../examples/production/api.py [production/api.py]
:::

::: details 展开 SQLAlchemy 任务表、领取与条件更新
<<< @/../examples/production/jobs.py [production/jobs.py]
:::

### 二、任务所有权与恢复粒度

Worker 每次领取使 attempt 递增，保存时同时核对代次、运行状态和租期。它在每笔调查前后续租。若旧进程在新进程接管后迟到，条件更新命中零行，旧进程停止。PostgreSQL 的 `SKIP LOCKED` 用来跳过被其他消费者锁定的候选记录。本机 SQLite 用于小规模练习，不以它的并发行为推断 PostgreSQL 容量。

这里按整笔订单保存进度。某笔调查已读完部分工具却尚未保存时，接管后可能重新读取这一笔。应用只重放只读查询。若要恢复到单笔内部的节点，再结合[第六篇的检查点](../agent/checkpoint)，为不同订单分配独立的执行标识。

::: details 展开 Worker 主循环中的一次调查
<<< @/../examples/production/worker.py [production/worker.py]
:::

### 三、限流、缓存和可追踪性

网关只为存在选择空间的动作调用模拟提供方。缓存键包括主体、策略版本以及角色、允许动作和上下文的摘要。缓存值仍要在当前动作列表里。按租户、分钟统计尝试次数，主提供方失败和备用调用分开计数。计数和过期设置在 Redis 事务里一起提交。达到上限时本例停止任务，不把限流解释成订单未到账。

API 把追踪头写入任务行，Worker 在接管时提取它。验收脚本使用内存导出器检查两个执行尝试属于同一条链路，默认独立进程只打印摘要。[第 18 章的跨进程示例](./tracing)还把片段导出到临时文件，按父编号还原两次尝试。这里未连接外部观测平台。

::: details 展开网关和追踪代码
<<< @/../examples/production/gateway.py [production/gateway.py]

<<< @/../examples/production/telemetry.py [production/telemetry.py]
:::

## 演练故障时先看这张表

| 现象 | 本例保留什么 | 排查入口 |
|---|---|---|
| 持续显示 QUEUED | 已受理的任务行 | 确认先启动 API，Worker 连接同一任务库 |
| 中断后暂时没人接管 | RUNNING 和尚未到期的租约 | 查看尝试代次、续租时间和 Worker 是否还在运行 |
| 提前审批返回 409 | 原状态与已完成项 | 等 WAITING_APPROVAL，再核对本批证据 |
| 取消后仍有一次旧请求返回 | CANCELLED 不会被旧结果覆盖 | 取消是协作式的，已经发出的请求可能结束得更晚 |
| 任务多次执行仍失败 | FAILED 与已保存结果 | 检查失败原因和重试上限，先排障再决定是否新建任务 |

本章完成的是本机工程演练。课堂身份不具备真实认证能力，审批人与申请人未分权，回执没有写入外部工单系统。上线前还需接入组织授权、审计与密钥管理、可用的模型服务、数据库迁移和容量监控。第 23 章的版本放量为模拟实验，本服务只提供一套教学策略。

::: details 为什么 A17 只查一次，提交审批却可以尝试两次？
第一次调查后 A17 已保存，接管时会跳过。重复审批通过读取已有成功回执返回相同结果。二者分别依赖任务进度和幂等决策。外部系统若也有写入，需要在该系统校验业务键。
:::

::: details 为什么暂时用数据库做任务队列？
受理和排队共用一行数据，减少两次独立写入间的失败窗口，适合这组小型演练。吞吐量扩大后要观察轮询开销、锁竞争、任务积压与索引，再决定是否引入独立队列。切换时仍要解决消息投递、重复消费和数据库提交的一致性。
:::

## 如果再晚一笔中断，为什么只补 P40

前面的脚本在 A17 保存后停。第二个测试把故障挪到 **T30 已经保存** 的瞬间。此时业务结果虽然是 `unknown`，但“调查过，证据不足”也算一份已经保存的调查结果。

| 阶段 | 这次新查的订单 | 任务库里有什么 |
|---|---|---|
| 第一次领取 | A17、T30 | review、unknown |
| 原租约有效 | 无法再次领取 | 两条不变 |
| 时钟推进一个租期，第二次领取 | 只有 P40 | review、unknown、presale |
| 同一批准发两次 | 没有重新调查 | attempt 为 2，只有 A17 一份回执 |

这里的“只补 P40”依赖保存点。若 T30 的请求已经发出，结果还没提交到库，接管者就看不到它，必须允许重放只读查询。要补查一笔已经标为未知的订单，也需要单独的业务决定。

::: details 对照两次领取的真实断言

`recorded` 收集第一次保存的订单，`resumed` 收集第二次保存的订单。`now` 是测试时钟，推进它可以精确检查租约到期的边界。

<<< @/../examples/tests/test_production_paths.py#takeover [test_production_paths.py · 在第二笔后中断]
:::

`tests/test_production.py` 还覆盖两种交错。审批方刚读到 RUNNING 时，Worker 把任务更新到 WAITING_APPROVAL，早到的批准得到冲突，重新读取后才能批准。另一条路径在首单保存后完成取消，Worker 在下一次状态检查停下，任务保持 CANCELLED。

主线项目到这里已经完整。需要处理第二种业务时，可以继续看[多业务网关选修](./platform)。准备从 Java 后端接入时，可以直接去[第十篇的技术路线](../hybrid/intro)。

**部署、发布与生产实战** · [本篇目录](../catalog#production) · [实验环境与复现](../reference#production)

延伸阅读 · [PostgreSQL 行锁与 SKIP LOCKED](https://www.postgresql.org/docs/current/sql-select.html) · [Redis 事务](https://redis.io/docs/latest/develop/using-commands/transactions/) · [SQLAlchemy 连接和事务](https://docs.sqlalchemy.org/en/20/core/connections.html) · [本机部署](./compose)
