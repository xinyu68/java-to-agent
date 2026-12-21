<script setup>
import McpLab from '../.vitepress/theme/McpLab.vue'
</script>

# Streamable HTTP 通信机制

同一个 `query_delivery` 要给多个内部应用调用，哪一方负责启动服务？换成 Streamable HTTP 后，服务端可以先独立启动，客户端只需要知道受信任的 MCP 端点。先在本机把服务和客户端放在同一个实验里，通过真正的 TCP 回环连接观察请求。

## 先看请求经过哪一层

| 层次 | 本例的值 | 用来判断什么 |
|---|---|---|
| HTTP 方法与路径 | POST /mcp | 请求是否到达正确端点 |
| JSON-RPC 方法 | tools/call | 正在调用工具，还是列举能力 |
| 工具名称 | query_delivery | 路由到哪个处理器 |
| 工具参数 | D20 | 本次查哪笔合成订单 |
| 业务状态 | sent | 发放侧实际返回了什么 |

在 2026-07-28 版协议中，每次客户端 JSON-RPC 请求使用独立 HTTP POST。工具调用需要携带 `MCP-Protocol-Version`、`Mcp-Method` 和 `Mcp-Name` 等请求头，它们应与消息体的对应信息一致。下例由 SDK 构造消息，我们在服务入口只读取工具方法和名称。

## 不占固定端口的真实 HTTP 实验

`server` 引用[上一章](./stdio)定义的单个工具，导入时不会启动子进程。它以 D20 为输入，返回包含订单号与 sent 的字典。`local_http` 在本机分配临时端口，把服务地址交给客户端，退出时清理。

<<< @/../examples/mcp_labs/m14_http.py [mcp_labs/m14_http.py]

```text
2026-07-28
POST /mcp query_delivery
{'order_id': 'D20', 'status': 'sent'}
```

`make_app` 创建一个 ASGI 应用。`observe` 像 Java Servlet Filter 一样，在转交给下游前查看请求。在 ASGI 的 headers 中，字段名已经变成小写字节串。程序只打印 `tools/call`，并未展示 SDK 可能产生的发现和列表请求。最后一行是客户端解码完成的结构化结果。

::: details 展开临时 HTTP 服务的完整实现
<<< @/../examples/mcp_labs/mid_local.py [mcp_labs/mid_local.py]

将端口设为 0，让操作系统分配可用端口。保留已绑定的套接字并交给 Uvicorn，避免先查空端口、再关闭重绑定产生竞争。`server.started` 为真后才让客户端发请求。退出时通过 `finally` 请求服务结束并等待任务退出。
:::

## 为什么名称里有 Streamable

当请求需要响应时，服务可以一次返回 `application/json`，也可以用 `text/event-stream` 承载请求相关的事件和最终响应。客户端应支持两种形式。SSE 的作用是传递事件，收到一条进度通知还不能认定工具已经执行成功。

- 旧版 HTTP+SSE 使用不同的连接方式。看到 SSE 响应，不足以判断服务器采用的是旧传输。
- 在 2026-07-28 版中，协议级会话和 `Mcp-Session-Id` 已移除。连接池可以复用 TCP 连接，应用仍要自行保存订单上下文与审批状态。
- 新版的响应流中断后，不沿用[第六篇应用自己实现的事件回放](../agent/stream)来续传。要重发原请求，应建立新请求并使用新编号，先确认业务是否允许重试。写操作尤其要核对上次结果。

下面并排比较两种传输。试着从“启动”切到“中断”，观察停止请求的方式发生了什么变化。

<McpLab mode="transport" />

## 本机调试的三个误区

1. 把端点直接粘到浏览器地址栏发的是 GET，不能替代 MCP 客户端的 POST 请求。
2. 端口能连通，不代表路径正确。若前面有反向代理，还要确认 MCP 请求头与流式响应没有被丢弃或缓冲。
3. 本机实验只监听回环地址。服务端需要校验 Origin，出现非法 Origin 应拒绝，调试时不要为图省事将本地数据服务暴露到所有网卡。

::: details 自测 · HTTP 返回 200 就证明订单已经发放了吗？
先解析 JSON-RPC 响应，检查是否存在协议错误，再检查工具结果、结构化数据与业务状态。只有业务规则认可的 sent 才是已发放证据。
:::

::: details 面试追问 · HTTP 无状态与 LangGraph 有状态会冲突吗？
两者管理的数据不同。MCP 请求携带解释该请求所需的信息，工作流通过任务号和持久化检查点管理长期进度。一次 HTTP 连接结束不意味着业务任务结束。
:::

## 不同请求的连接断开，含义不同

有一条 `subscriptions/listen` 正等候通知，另一条 `tools/call` 正查询发放。两者都经过同一个 MCP 端点。即使同一客户端能复用底层连接，服务也要区分两条响应流各自对应的请求。

- **查询流断开。** 2026-07-28 的 Streamable HTTP 规定，服务端把关闭 SSE 响应流视为取消该请求。应用要继续向下游传播取消，释放连接和并发许可。已经提交到外部系统的动作不会因为断流自动回滚。
- **订阅流断开。** 客户端终止使用这条订阅，重新发起监听并确认过滤条件，随后强制刷新目录。不要等候断开期间的旧通知自动补发。
- **只收到进度。** 已收到进度帧不代表收到最终结果。记录最后一次进度和当前请求的截止时间，超时后明确标为未知。

在代理前后分别观察首次响应头、第一帧和结束时间。用短的工具查询和保持打开的订阅做两次对照。若短查询正常而通知从不到达，检查订阅确认、代理缓冲和空闲连接超时。不要把增大所有请求的等待时间当作修复。

::: details 真正走一次订阅请求
右键 `try_mcp_discovery.py`。本章原示例只观察查询请求。订阅实验还需要持续的事件流，因此保留 SSE 响应能力。尤其不要把只做一次性 JSON 回包的成功当成已通过订阅验收。
:::

## 自己动手

在 PyCharm 中运行 `mcp_labs/m14_http.py`。把调用的 D20 换成 A17。再给 `streamable_http_app` 传入 `json_response=True`，比较业务结果。

::: details 展开参考解法与验收结果
A17 都应返回 empty。若想查看响应类型，可以在 PyCharm 调试器观察响应起始帧，或参考[授权实验](./auth)中读取 HTTP 响应的代码。改变传输的响应表示不会把空记录变成超时。
:::

**传输协议、调试与客户端接入** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [Streamable HTTP 规范](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http) · [2026-07-28 变更记录](https://modelcontextprotocol.io/specification/2026-07-28/changelog) · [SDK 迁移指南](https://py.sdk.modelcontextprotocol.io/migration/)
