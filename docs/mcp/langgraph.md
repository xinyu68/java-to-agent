# LangGraph 集成 MCP

第六篇的图有一个明确的边界。`plan` 决定下一步动作，`observe` 负责拿到结果，`assess` 用已核实的事实给出结论。要让发放服务独立运行，优先替换读取节点，审批与建单仍沿用原来的图。

## 画出最小改动

```text [工具调用路径]
plan → observe → plan
         ├─ query_order       → 本地
         ├─ query_payment     → 本地
         ├─ query_delivery    → stdio 子进程
         └─ search_rules      → 本地
证据收齐后 → assess → 结束或人工复核
```

已有 `build` 允许传入一个可选的 `observer`。不传时使用原来的同步读取节点。现在提供一个异步函数，并在路由表中**只登记发放查询**。其余工具按迁移计划留在本地，已经迁移的工具遇到错误要报告失败，不能背着调用者改查旧数据。

## 先看调用方

`stdio()` 使用当前 Python 解释器和相对于源码定位的入口启动服务。`initial` 建立订单所属人、订单号、课堂时钟与空事实集合。这里 A17 和 T30 用不同的线程，防止已查过的证据影响下一个任务。

<<< @/../examples/mcp_labs/m22_langgraph.py [mcp_labs/m22_langgraph.py]

```text
A17 review
[('query_order', 'local'), ('query_payment', 'local'), ('query_delivery', 'mcp'), ('search_rules', 'local')]
T30 unknown
[('query_order', 'local'), ('query_payment', 'local'), ('query_delivery', 'mcp')]
```

两笔订单都在 10:20 查询，都已经扣款。A17 的第三次观察是 empty，下一步检索到 A1，超过 15 分钟，暂停等待人工。T30 的第三次观察是 timeout，发放状态未知，图直接结束。打印 mcp 只能证明调用来源，不能证明业务状态为已发放。

## 观察怎样进入 State

`make_observer("alice", routes)` 返回一个异步函数。调用前校验任务身份是否与这个服务实例绑定的课堂身份一致，再读取 `action`。`read` 对远端结果做了三层检查。

1. 在截止时间之前拿到工具响应。超出本地预算会抛出 `ReadFailure("deadline")`。
2. 排除工具错误，再根据工具名选择响应模型。若缺少字段，Pydantic 会拒绝不完整的结构。
3. 对照原订单号和允许的业务状态。出现串单或陌生状态就停止，禁止把无效结果写入 facts。

只有通过检查才返回字典更新。facts 字段用字典展开保留旧事实，events 字段有追加规则，只需返回本次新增的一条。可回看[第六篇的状态更新实验](../agent/state)。

::: details 展开完整异步读取节点和路由逻辑
<<< @/../examples/mcp_workshop/reader.py [mcp_workshop/reader.py]
:::

## 两条生命周期不要混在一起

MCP 连接是运行时资源。LangGraph 检查点保存可序列化的业务事实与待办位置。服务进程重启时，应该重新创建客户端、核对工具列表、重新绑定授权，再按原线程恢复图。不要把客户端、套接字、令牌放进 State。

脚本使用 `InMemorySaver` 观察一次挂起，退出后不会保留它。需要跨进程恢复时按[第六篇的磁盘检查点](../agent/recovery)接入可持久化保存器。由于新节点需要 await，使用异步图时也应选择支持异步操作的保存器。

::: details 自测 · 为什么调用 graph.ainvoke 而非 graph.invoke？
新 observe 节点必须等待异步客户端。ainvoke 让图的运行环境调度协程。不要在已经运行的事件循环里再嵌套 asyncio.run。
:::

::: details 面试追问 · 如何判断问题属于传输层还是业务层？
先检查是否收到合法的工具结果。T30 的状态来自已完成的响应，图可以据此生成 unknown。若本地截止时间先到，观察值缺失，此例让节点抛错保留失败现场，不能凭空写入 empty。
:::

## 从检查点恢复，哪些对象要重建

假设发放查询已完成，图在人工复核处暂停。进程退出后，原来的 MCP 连接也结束。恢复不能靠把一个 Python 客户端塞进 State，再原样取出来。

| 适合记录的业务信息 | 恢复时应重新取得的运行资源 |
|---|---|
| 任务编号、业务订单号、观察时间 | 当前已认证主体与访问范围 |
| 已核对的发放状态、证据来源与修订 | 与可信目标的 Client、工具清单及当前契约 |
| 等待审批的动作与业务幂等键 | 有效审批记录和下游执行状态 |

在 `mcp_workshop/reader.py` 中，`make_observer(owner, routes)` 把客户端留在运行期闭包里，节点只把经过检查的值与事件写回图。重新连接后，若原任务与当前主体不符，必须停止；若证据已经过期，重查对应依赖再做决定。重新执行一个节点也可能触发外部调用。

::: details 检查一条容易漏掉的降级路径
示例中 routes 为空代表开发者有意选择本地函数。若生产环境里一个必需的远程服务发现失败，不能把这个错误解释成“用户配置了本地执行”。启动时校验必需路由，缺失时关闭相关能力，避免绕开服务的授权与审计。
:::

## 自己动手

在 PyCharm 打开 `mcp_labs/m22_langgraph.py`。先把 20 改成 5，保持工具路由不变。然后恢复 20，将路由改成空字典，比较每一步来源。

::: details 展开参考解法与验收结果
第一次 A17 从 review 变成 wait，T30 继续是 unknown。第二次所有读取来源都变成 local，终态恢复为 review 与 unknown。这里专门改变迁移配置作为对照，实际断网不应自动改动该配置。
:::

**Agent 集成与综合实战** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [LangGraph 图与节点](https://docs.langchain.com/oss/python/langgraph/graph-api) · [检查点后端](https://docs.langchain.com/oss/python/langgraph/checkpointers) · [MCP stdio](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio)
