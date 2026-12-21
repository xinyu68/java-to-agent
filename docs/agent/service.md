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

`make_app` 创建 FastAPI 实例，绑定传入的临时库路径。`with TestClient(...)` 触发应用生命周期，打开连接并构建图，退出时释放连接。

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

**并发边界。** 当前接口的一把进程内锁保护共享 SQLite 连接，执行图时也持有锁。适合复现审批竞争，不宜在锁内等待真正的长模型调用。后台执行需要独立的任务生命周期和取消信号，参见[执行追踪](./trace)。

## 自己动手

在 PyCharm 中运行 `agent_labs/a21_service.py`。把取消改成拒绝，再把 minute 改为 5。比较两次结果。

::: details 展开参考解法与验收结果
用 `c.post(path + "/resume", json={"decision":"reject"})`。20 分钟时返回 rejected。5 分钟时创建完成即为 wait，没有审批点，恢复返回 409。此时应读取 status_code 或 detail，不要对错误体取 status。
:::

**Agent 服务化与工程实践** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [FastAPI 接口测试](https://fastapi.tiangolo.com/tutorial/testing/) · [中断与恢复](https://docs.langchain.com/oss/python/langgraph/interrupts) · [持久化](https://docs.langchain.com/oss/python/langgraph/persistence)
