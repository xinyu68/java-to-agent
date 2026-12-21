# Agent 流式输出

界面上先显示“已查订单”，再显示“等待复核”。还有一种效果是答案逐字出现。它们来自不同的事件源，不能把每个输出片段都视为任务完成。

## 选择事件通道

| 通道 | 收到什么 | 适合展示 |
|---|---|---|
| `updates` | 节点提交的局部更新 | 步骤和结果状态 |
| `messages` | 消息片段与来源元数据 | 模型生成中的正文 |
| `custom` | 开发者主动上报的信息 | 例如分批处理的进度 |

在 `version="v2"` 下，外层事件提供 type、ns、data 等字段。以下只订阅 updates，在 data 中取节点名与增量。与[条件路由](./routing)里直接消费默认输出格式的写法区分开。

## 把实际节点更新送给 FastAPI

`/live` 每次请求即时跑两步。使用 `response_class=EventSourceResponse` 时直接 yield 事件，FastAPI 负责序列化。示例打印非空行，真实 SSE 帧之间还有空行。

<<< @/../examples/agent_labs/a22_stream.py [agent_labs/a22_stream.py]

```text
event: query
data: "empty"
event: check
data: "wait"
```

data 中的引号来自 JSON 编码。拿到字符串后，浏览器按 JSON 解码即可。TestClient 将结果收齐后再打印，这只能验证帧内容与顺序，不能用于测量首段到达时间。

## 如果需要逐段显示模型回答

<<< @/../examples/agent_messages.py [agent_messages.py]

```text
reply 已
reply 扣
reply 款
```

这个模型替身按字符发送。真实服务商可能合并片段或产生空片段，字符数和 token 数没有固定对应关系。只转发允许公开的节点和文本，不把内部工具参数原样发送给客户端。

## 断开后如何续读

综合服务的 GET events 回放已保存的事件快照，每条从 1 开始编号。收到 `Last-Event-ID: 9` 时只发送第 10 条及以后。审批完成后再连一次即可读取新增记录。它不会重新运行任务。需要持续订阅时还要有新的事件来源、心跳与停止条件。

::: details 自测 · 客户端只显示一半文本就断开，能标记完成吗？
不能。等待明确的终态或通过任务查询确认。断流可能只发生在传输端，后端仍然有机会继续执行。
:::

::: details 面试追问 · 怎样避免 SSE 接口把权限错误包进 200？
在生成器真正开始输出前完成鉴权和任务归属检查。综合示例把 trace 放在 Depends 中先求值，未授权请求直接返回 404。
:::

## 断在第九条以后，收到什么才算恢复成功

运行 `tests/test_agent.py` 中的 test_replay。A17 到达复核时有四组 plan、tool，再加一条 decision，共九条。浏览器此时断网。后台批准后，新快照多出两条，带上 `Last-Event-ID: 9` 重连应该只看见下面的事件。这里省略 data 字段。

```text
id: 10
event: approval

id: 11
event: ticket
```

把游标改成 8，应先收到 decision。改成 11，响应体为空。旧的游标只能与原任务一起使用。客户端按任务号和事件序号去重，确认事件已处理后才推进游标。握手时重新校验访问者，游标本身不能证明用户有权读取任务。

::: details 在线推送与快照回放能共用一个断线恢复方案吗？
章节里的 live 接口展示节点实时更新。综合服务的 events 读取一份快照后结束，不会在连接里等下一次审批。要做持续订阅，应给持久化事件分配稳定序号，接入实时流后补齐切换窗口内的缺口。若历史已清理，返回可识别的过期结果，让客户端先获取完整快照。
:::

## 自己动手

在 PyCharm 中运行 `agent_labs/a22_stream.py`。将 live 的第二个状态改为 `unknown`，然后单独运行 `agent_messages.py` 对比。

::: details 展开参考解法与验收结果
节点通道第二个事件仍叫 check，数据变为 "unknown"。消息通道仍来自 reply。两份脚本独立运行，不会修改彼此的输入。
:::

**Agent 服务化与工程实践** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [LangGraph 流式事件](https://docs.langchain.com/oss/python/langgraph/streaming) · [模型增量与事件](https://docs.langchain.com/oss/python/langchain/streaming) · [FastAPI SSE](https://fastapi.tiangolo.com/tutorial/server-sent-events/)
