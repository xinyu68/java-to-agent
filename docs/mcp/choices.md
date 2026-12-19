# MCP、Function Calling 与传统 API

“已经给模型定义了函数，为什么还要 MCP？”把一次操作拆成三个问题。**模型想做什么，应用怎样调用服务，服务怎样查询业务系统？** 同一次任务里，这三个问题可以有不同的答案。

## 沿着 A17 看三个边界

| 边界 | 例子 | 谁负责 |
|---|---|---|
| 模型与应用 | 模型建议执行 `query_delivery` | 应用审查工具名、参数和本次授权 |
| 应用与 MCP 服务 | 客户端发送 `tools/call` | MCP 约定发现、调用和结果格式 |
| MCP 服务与后端 | 发放服务接收 `orderNo` | 业务 API 校验身份、读取记录、解释状态 |

[第四篇的 Function Calling](../llm/loop)描述模型如何表达工具调用意图，以及应用如何把结果交回模型。普通程序也能直接使用 MCP Client。接入 MCP 后，原先读取数据库的 Java 服务仍可以通过 HTTP 或 RPC 提供业务能力。

## 参数为什么会变三次

以下脚本只模拟三个边界的字段转换，不发送请求。假设模型适配层收到 JSON 字符串参数，MCP 方法要求参数对象，原有 Java DTO 又使用驼峰字段 `orderNo`。观察字符引号和字段名的变化。

<<< @/../examples/mcp_labs/m02_choices.py [mcp_labs/m02_choices.py]

```text
方法参数 {'name': 'query_delivery', 'arguments': {'order_id': 'A17'}}
业务入参 {'orderNo': 'A17'}
回填关联 c7 empty
```

`json.loads` 将字符串解码成字典。第二行把教学工具的 `order_id` 映射为老系统的 `orderNo`。最后保留 `c7`，它让模型适配层知道这份结果属于哪次提议。这里省略了身份校验和完整协议外层，[下一节](./architecture)讨论职责，[第 4 章](./protocol)再看报文。

## 两个常见误判

**HTTP 和 MCP 可以同时出现。** HTTP 能承载 MCP 请求，MCP 服务内部也可以再调用已有 HTTP 接口。已有的 `GET /orders/A17` 要让通用 MCP 客户端直接发现和使用，还需在服务侧提供相应的 MCP 接口或适配层。

**有了 Schema 仍要校验。** JSON 解码成功只说明语法可读。若收到 `{"order_id":17}`，还要检查字段类型、格式、调用者权限以及可访问范围。

若你在 Java 项目里做过 DTO 转换，重点是保持业务语义。将“下游超时”统一转成空列表，字段类型依然匹配，业务结论却变了。

::: details 自测 · 模型提议中的 call_id 和 MCP 的请求 id 有什么关系？
前者匹配模型工具调用与回填，后者匹配客户端和服务端的一次 JSON-RPC 往返。应用可以维护两者的关联，它们不必相同。
:::

::: details 面试追问 · 已经有 OpenAPI 描述，接入 MCP 还需要做哪些设计？
复用已有接口和类型定义，重新挑选适合当前任务的操作、参数范围、可见字段与异常语义。还要明确如何代表当前访问者调用后端，以及工具描述如何随业务版本变化。
:::

## 自己动手

在 PyCharm 中运行 `mcp_labs/m02_choices.py`。先将 `proposal` 中的工具名改为 `query_payment`。再恢复工具名，把订单号改为 `D20`。

::: details 展开参考解法与验收结果
第一次应在构造业务入参之前停止。第二次打印的业务入参应含 `D20`。脚本的返回值是写死的演示数据，若要核验 D20 的真实教学结果，还需要换成[上一章](./intro)的查询函数。
:::

**MCP 核心原理** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [MCP 架构概览](https://modelcontextprotocol.io/docs/2026-07-28/learn/architecture) · [模型工具调用](https://developers.openai.com/api/docs/guides/function-calling/) · [工具协议](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
