# 使用 FastAPI 封装 Agent

等待人工审批可能需要几分钟甚至几天。让调用方拿到稳定任务编号，之后查询或恢复，比一直保持创建请求更容易控制。这个教学服务在一次请求里同步执行到下一次等待或结束，返回时可以直接检查状态。

## 六个接口的契约

公共前缀为 `/agent/tasks`。创建体只收 `{"order":"A17","minute":20}`，minute 表示课堂时钟 10 点后的分钟数，实际业务应从可信系统取得时间。

| 方法和后缀 | 结果 |
|---|---|
| POST 根路径 | 201，返回 id、status、answer、evidence 和运行模式 |
| GET /{task} | 查看任务当前状态 |
| GET /{task}/trace | 获取已记录的事件数组 |
| GET /{task}/events | 用 SSE 回放已保存事件 |
| POST /{task}/resume | 输入 `{"decision":"approve"}` 或 `{"decision":"reject"}` |
| POST /{task}/cancel | 取消待复核任务，不需要请求体 |

## 不开端口走一遍请求

用 PyCharm 打开 [配套工程](/workshop.zip)中的 `document-workshop`，选 Python 3.12 项目解释器，右键运行 `agent_labs/a21_service.py`。`make_app` 创建 FastAPI 实例，绑定传入的临时库路径。`with TestClient(...)` 触发应用生命周期，打开连接并构建图，退出时释放连接。

<<< @/../examples/agent_labs/a21_service.py [agent_labs/a21_service.py]

```text
201 review
A1
cancelled
409
```

第一次请求得到 review。查任务可见 A1 条款，取消后状态变成 cancelled。再次批准返回 409，含义是这个请求和当前状态冲突。若字段格式错误则是 422。把这两类失败分开，客户端才知道应该刷新状态还是修正输入。

## 请求如何找到正确的图

`agent/api.py` 用服务端生成的任务编号作线程键。每次查询先读快照，再比对 owner。恢复时把读取、状态检查和提交决定放在同一个进程锁里。只允许挂起中的 review 任务接受决定。

下面是 `make_app` 内真正注册路由的部分。`User` 由 FastAPI 依赖提供，在课堂中用请求头切换合成身份。`Query` 只允许订单和模拟时钟，`Decision` 只允许 approve 或 reject。业务字段校验与“当前是否可以批准”需要分别处理。

<<< @/../examples/agent/api.py#tasks [agent/api.py · 查询、创建与批准]

把 `create` 看成 Spring Controller 调用应用服务。它分配任务号作为 `thread_id`，用 `initial` 建立初始事实，在 `invoke` 返回时用 `present` 组装响应。`lookup` 对任务不存在和身份不符统一返回 404。`decide` 在同一次加锁中重新读取状态，排除“页面打开时可审批，点击时已取消”的情况。`Command(resume=...)` 只携带用户决定，接口不接受客户端替换 facts。

这个锁会让所有任务排队，适用于本地课堂。实际长任务可以用持久队列和独立执行进程，让 HTTP 层先返回受理结果。取消运行中的外部请求还要支持协作式终止，课堂版只取消等待中的审批。

::: details 自测 · 连续发两次完全相同的创建请求会怎样？
当前创建接口会产生两个任务号。单任务的审批防重并不覆盖创建请求。若客户端需要安全重试，须为创建意图增加独立幂等键。
:::

::: details 面试追问 · 为什么没有开放任意更新状态的 PATCH？
状态包含已核实的工具结果和审批边界。只开放明确的动作接口，由后端检查当前状态和权限后推进。
:::

## 创建请求超时，刷新页面要发哪个请求

课堂接口每收到一次 POST 都分配新的随机任务号。浏览器等不到 201 就自动重发时，两次调查可能都进入 review。即使工单表对单个任务做了唯一约束，两次调查仍然是两个不同的键。

| 前端最后可靠的信息 | 恢复策略 |
|---|---|
| 已收到任务号 | 按原编号 GET，按最新状态渲染按钮 |
| 批准请求已经发出，但连接断开 | 先查询任务和业务回执，避免重建任务 |
| 创建超时，连编号也没有 | 当前课堂接口无法安全找回，生产版要支持稳定的客户端请求号 |

在 `tests/test_agent.py` 中连续两次调用 open_case，比较得到的 URL。若增加创建幂等，按当前身份和请求号保存请求内容摘要与任务号。相同请求重发返回原任务号，同一请求号换订单返回冲突。把请求号接入数据库唯一约束，避免两个进程同时通过“还没有”检查。

**并发边界。** 当前接口的一把进程内锁保护共享 SQLite 连接，执行图时也持有锁。适合复现审批竞争，不宜在锁内等待真正的长模型调用。后台执行需要独立的任务生命周期和取消信号，参见[执行控制](./limits)。

## 写入已提交，为什么刷新任务页会出现 500

设审批通过后发放复查仍为空。图已保存 approved，接下来 ticket 节点在 SQLite 插入一行。恰在提交后、把 ticketed 写入检查点之前抛出异常。现在系统有两份看起来矛盾的记录。

| 去哪里查 | 真实值 | 能证明什么 |
|---|---|---|
| 图快照 | status 为 approved，next 为 `("ticket",)`，没有复核中断 | 人已经批准，图还没记录最后结果 |
| 工单表 | task 为 t1 的记录有一条 | 这次模拟写入已经提交 |

原来的 `present` 用 `ANSWERS[s["status"]]` 取文案，却只给 review、ticketed 等常见结果配了文字。此时访问 `ANSWERS["approved"]` 会抛 KeyError，于是连只读查询都失败。现在 `agent/domain.py` 明确给 approved 配置“审批已通过，工单结果待核对，请勿重复批准。”，还为 running 和复查失效的 stale 提供了独立文案。

```json [恢复前 GET 的关键字段]
{
  "id": "t1",
  "status": "approved",
  "answer": "审批已通过，工单结果待核对，请勿重复批准。"
}
```

GET 返回 200，表示能查询到任务。客户端此时要隐藏批准按钮，同时显示待核对提示。不能根据 approved 报告建单成功，也不能把它改回 review 再批准一次。

### 在临时库中制造一次写后故障

在 PyCharm 中运行 `tests/test_agent.py` 的 `test_crash_after_commit`。测试从图层注入异常，再用真实 FastAPI 路由验证读取与审批。它没有在网页上增加一个任意重跑节点的接口。

<<< @/../examples/tests/test_agent.py#crash [tests/test_agent.py · 提交异常、读取、恢复]

1. 在 `raise RuntimeError` 断下，确认 `write_once` 已经返回。这个异常由测试预期捕获，故障本身仍然存在。
2. 在 `pending = client.get(item)` 之后读响应。相同任务 GET 为 200，重复批准为 409，另一身份为 404。查询没有发起新的写入。
3. 在 `app.invoke(None, cfg)` 前确认下一步是 ticket。故障写入器已替换，任务号仍是 t1。原线程续跑时目标绑定和工单唯一键允许安全重放，之后 GET 为 ticketed，工单表仍只有一行。

::: details 故障题 · 如果写入的是外部 HTTP 系统，可以直接照搬第三步吗？
先根据原业务键查询外部回执，核实目标和状态。对端没有幂等协议且结果未知时要转入核对，不能直接重发。此处的 `None` 表示在原线程继续待执行的节点，`Command(resume=...)` 则用于回答一个仍在等待的中断。
:::

## 自己动手

在 PyCharm 中运行 `agent_labs/a21_service.py`。把取消改成拒绝，再把 minute 改为 5。比较两次结果。

::: details 展开参考解法与验收结果
用 `c.post(path + "/resume", json={"decision":"reject"})`。20 分钟时返回 rejected。5 分钟时创建完成即为 wait，没有审批点，恢复返回 409。此时应读取 status_code 或 detail，不要对错误体取 status。
:::

**Agent 服务化与工程实践** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [FastAPI 接口测试](https://fastapi.tiangolo.com/tutorial/testing/) · [中断与恢复](https://docs.langchain.com/oss/python/langgraph/interrupts) · [持久化](https://docs.langchain.com/oss/python/langgraph/persistence)
