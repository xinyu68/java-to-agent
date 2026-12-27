<script setup>
import McpLab from '../.vitepress/theme/McpLab.vue'
</script>

# MCP 协议与通信原理

日志显示模型调用编号为 `c7`，业务订单是 `A17`，MCP 响应的 `id` 却是数字 7。查错时先弄清正在观察哪一段通信。本章只看 Client 和 Server 之间的消息，使用 **2026-07-28** 协议。

## 从发现到调用

| 消息 | 想知道什么 | 应检查的字段 |
|---|---|---|
| `server/discover` | 服务支持哪些版本与能力 | 服务身份、支持的协议与能力 |
| `tools/list` | 当前可用工具的名称和结构 | `tools`、`inputSchema`、可选的 `outputSchema` |
| `tools/call` | 对某个工具发起一次调用 | `params.name` 与 `params.arguments` |

本版要求服务端实现 `server/discover`。客户端可以选择先调用它，也可以在已有兼容信息时直接使用其他方法。旧文档中先发 `initialize`、再发 `notifications/initialized` 的顺序属于旧协议。新版每次请求在 `params._meta` 携带协议版本与本次相关的客户端能力。下面还提供推荐的客户端身份信息。

## 读懂一对 JSON-RPC 消息

以下 Python 字典是可离线检查的教学报文。`jsonrpc` 表示底层消息格式版本，`protocolVersion` 表示 MCP 版本。有了 `method` 才知道这是一次工具调用，`params.name` 则指明具体工具。

<<< @/../examples/mcp_labs/m04_protocol.py [mcp_labs/m04_protocol.py]

```text
('A17', 'empty')
需要补充输入 仍在等待 [8]
通知 仍在等待 [8]
('D20', 'sent') 仍在等待 []
```

第一行独立演示正常查询。后三行属于另一组并发请求。`pending` 是等待响应的编号到订单的映射。`pop` 取出订单并删除对应条目，所以同一编号的重复响应不会被再次交付。

请求的 `id` 必须是字符串或整数，不能为 null，同一个发送方不能复用仍在等待响应的编号。正常响应沿用该编号。`resultType: "complete"` 表示本轮得到最终结果，仍需检查 `isError`，再使用 `structuredContent`。若为 `input_required`，表示还需补充输入，不能提前把本轮当作任务结束。

## 把错误与通知分开

请求结构错误可能返回顶层 `error`，工具本身的执行错误通常在 `result` 中以 `isError` 标识。通知有方法名但没有请求 id，不需要匹配响应。例如服务声明并支持工具列表变化通知时，已订阅的客户端可以收到变动提示，再刷新列表。

Java 开发者可以把请求 id 类比为一次 RPC 关联号。它不等同于业务主键，也不能代替[写入幂等键](../agent/idempotency)。

## 逐帧检查发现与调用

切换到 `tools/list` 看输入结构，再切换到 `tools/call`，找到真正的订单值。注意调用没有把整份工具定义再发一遍。

<McpLab mode="protocol" />

::: details 每个请求都要附上版本，就必须每次先做发现吗？
无须每次额外发发现请求。MCP 版本字段和 server/discover 解决不同问题，前者标明本次请求使用的版本，后者帮助选择兼容版本与能力。
:::

::: details 为什么看到网络响应就不能直接把工具结果交给模型？
先检查响应是否匹配本次请求、是否存在协议错误、结果是否完整、工具是否执行成功，最后再校验业务数据和可展示范围。传输成功只证明收到了消息。
:::

## 收到三条消息，为什么只有一条能交给业务？

| 收到的报文 | 处理完还在等谁 | 是否产生发放事实 |
|---|---|---|
| 7 返回 `input_required` | 8 | 没有。7 这次往返结束，任务仍需要补充输入 |
| 工具列表变化通知 | 8 | 没有。通知交给目录管理逻辑 |
| 8 返回 `complete`，D20 匹配且状态为 sent | 无 | 只交付 D20 的发放事实 |

表中补充输入和通知帧只保留分派所需字段，没有演示续传或订阅握手。实际的[订阅流](./discovery)还会携带订阅标识。收到顶层 `error` 或工具失败时，也不能去读正常的发放字段。

本例限定在教学数据的响应分派，完整报文解析和协议版本协商由 SDK 负责。整数 `7` 和字符串 `"7"` 不是同一个请求编号。只看屏幕上的字符很容易忽略这个区别。

**MCP 核心原理** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [JSON-RPC 2.0](https://www.jsonrpc.org/specification) · [MCP 消息与元数据](https://modelcontextprotocol.io/specification/2026-07-28/basic) · [协议变更记录](https://modelcontextprotocol.io/specification/2026-07-28/changelog)
