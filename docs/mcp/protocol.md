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
tools/call query_delivery 7
{'order_id': 'A17', 'status': 'empty'}
```

请求的 `id` 必须是字符串或整数，不能为 null，同一个发送方不能复用仍在等待响应的编号。正常响应沿用该编号。`resultType: "complete"` 表示本轮得到最终结果，仍需检查 `isError`，再使用 `structuredContent`。若为 `input_required`，表示还需补充输入，不能提前把本轮当作任务结束。

## 把错误与通知分开

请求结构错误可能返回顶层 `error`，工具本身的执行错误通常在 `result` 中以 `isError` 标识。通知有方法名但没有请求 id，不需要匹配响应。例如服务声明并支持工具列表变化通知时，已订阅的客户端可以收到变动提示，再刷新列表。

Java 开发者可以把请求 id 类比为一次 RPC 关联号。它不等同于业务主键，也不能代替[写入幂等键](../agent/idempotency)。

## 逐帧检查发现与调用

切换到 `tools/list` 看输入结构，再切换到 `tools/call`，找到真正的订单值。注意调用没有把整份工具定义再发一遍。

<McpLab mode="protocol" />

::: details 自测 · 每个请求都要附上版本，就必须每次先做发现吗？
无须每次额外发发现请求。MCP 版本字段和 server/discover 解决不同问题，前者标明本次请求使用的版本，后者帮助选择兼容版本与能力。
:::

::: details 面试追问 · 为什么看到网络响应就不能直接把工具结果交给模型？
先检查响应是否匹配本次请求、是否存在协议错误、结果是否完整、工具是否执行成功，最后再校验业务数据和可展示范围。传输成功只证明收到了消息。
:::

## 用两个同时在途的请求练习关联

当前有 `7 → A17` 和 `8 → D20` 两次查询。D20 先返回，接下来是一条工具目录变更通知，最后才收到 A17。按发送顺序把结果塞回队列会认错订单。

```python [只保留本例用来关联的字段]
pending = {7: "A17", 8: "D20"}
frames = [
    {"id": 8, "result": {"order_id": "D20"}},
    {"method": "notifications/tools/list_changed"},
    {"id": 7, "result": {"order_id": "A17"}},
]
for frame in frames:
    if "id" not in frame:
        print("另行分派", frame["method"])
        continue
    order = pending.pop(frame["id"])
    assert frame["result"]["order_id"] == order
    print(order)
assert not pending
```

这里刻意省略外层 JSON-RPC 字段和订阅元数据，只演算关联。打印顺序是 D20、另行分派、A17。重复或未知编号在这个小程序中触发 KeyError。实际 SDK 还会区分请求、响应、错误和通知，服务端也可能发起带 id 的请求。不能照搬这个简化循环实现通用分派器。

在新版[订阅流](./discovery)中，目录通知通过元数据携带订阅标识。它与工具调用的请求编号用途各异，不能拿它替某个未返回的查询补结果。

## 自己动手

在 PyCharm 中运行 `mcp_labs/m04_protocol.py`。将模拟响应中的 `"id": 7` 改为 `"id": 8`，保留请求编号 7。再把两处同时改为字符串 `"req-7"`。

::: details 展开参考解法与验收结果
第一次会抛出“响应编号不匹配”，不应继续处理状态。第二次能正确配对。再试一次只将其中一边改为字符串 `"7"`，注意它与数字 7 不相等。
:::

**MCP 核心原理** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [JSON-RPC 2.0](https://www.jsonrpc.org/specification) · [MCP 消息与元数据](https://modelcontextprotocol.io/specification/2026-07-28/basic) · [协议变更记录](https://modelcontextprotocol.io/specification/2026-07-28/changelog)
