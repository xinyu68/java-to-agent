# LangChain Agent 开发

还记得手写循环中的两次 `append` 吗？现在让 LangChain 处理消息拼接、工具分发和再次请求。先验证框架实际执行了工具，再讨论模型能否选对工具。

## 在当前版本使用哪个入口

旧教程常见 `langgraph.prebuilt.create_react_agent`。LangGraph v1 的迁移指南推荐 `langchain.agents.create_agent`。本章用 LangChain 1.7.0，依赖版本见[第六篇环境](../reference#agent)。

| 代码 | 接管的工作 |
|---|---|
| `@tool` | 根据函数名、文档字符串和类型生成工具描述 |
| `AIMessage.tool_calls` | 结构化表达动作、参数和本次编号 |
| `@before_model` | 在每次模型调用前检查状态 |
| `create_agent` | 构造带模型和工具循环的可执行对象 |

## 真执行工具，固定模型输出

`Script` 继承消息替身，依次给出调用 payment 和结束回答。它的 `bind_tools` 直接返回自己，因为动作已经预设。框架仍然要查找工具、实参校验和执行函数。

<<< @/../examples/agent_labs/a09_langchain.py [agent_labs/a09_langchain.py]

```text
本轮最后一条 human
本轮最后一条 tool
human A17 付了吗
ai 请求工具
tool paid
ai 已扣款
```

先读前两行。第一次进入模型时，最后一条来自人。第二次来自工具。中间插入的 `tool paid` 是 Python 函数计算的，不在两条预设响应里。

## 防止测试产生错觉

把工具改成返回 `unpaid`，末行依然会写“已扣款”。固定消息替身不理解上下文，恰好可以用这个矛盾划清测试边界。应分别断言工具轨迹与答案是否受证据支持。

Middleware 与 Spring 拦截器有相似之处，但一次 HTTP 请求可能触发多次模型调用。按请求初始化的预算不应在每次 `before_model` 时重新置满。

::: details 自测 · 谁创建中间那条 ToolMessage？
框架执行工具后，将返回值和对应的调用编号组装成消息。脚本只提供两条 AIMessage。
:::

::: details 面试追问 · 为什么还要学底层图？
预置循环适合通用工具选择。若要求固定顺序、人工审批、专门的超时终态，显式图能把这些约束独立表达并测试。
:::

## 逐条检查框架帮你保存的消息

不要只打印最后一条。把下面的语句加到 `a09_langchain.py` 的末尾，从同一个 result 读取工具提议和真实执行结果。

```python [在原实验后追加]
human, proposed, observed, final = result["messages"]
call, = proposed.tool_calls
print(call["name"], call["args"], call["id"])
print(observed.name, observed.tool_call_id, observed.content)
assert call["id"] == observed.tool_call_id
```

```text
payment {'order': 'A17'} p1
payment p1 paid
```

第一行由模型替身生成。第二行的内容来自实际函数。`call, = ...` 同时对“恰好一个调用”做了解包检查，它适用于这道固定测试题。生产中要分别处理零个、一个和多个提议。

::: details 改成多租户以后，函数参数里的订单号还能完全相信吗？
不能。当前函数用一条固定订单验证框架调用顺序。业务系统里应从可信上下文获取用户，并按用户约束查询。若用户已指定订单，可连订单号也放进 Runtime，模型只能选择动作。下一章[中间件实验](./middleware)会演示。
:::

在 Java 里常将请求拦截器用于统计 HTTP 请求。在这里，模型调用层数取决于循环。上例只有一次 invoke，却有两次模型处理、一次工具执行。分别保留入口请求数、模型调用数、工具执行数，才能说明费用变化。

## 自己动手

在 PyCharm 中运行 `agent_labs/a09_langchain.py`。把调用的订单改成 `B01`。在最后检查第三条消息的内容与编号。

::: details 展开参考解法与验收结果
工具应返回 `unknown`，最终文本依旧由脚本固定。断言 `result["messages"][2].tool_call_id == "p1"`，再单独检查该消息的 `content`。
:::

**LangChain 与 LangGraph 入门** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [LangChain Agents](https://docs.langchain.com/oss/python/langchain/agents) · [中间件](https://docs.langchain.com/oss/python/langchain/middleware/overview) · [LangGraph v1 迁移](https://docs.langchain.com/oss/python/migrate/langgraph-v1) · [测试替身](https://docs.langchain.com/oss/python/langchain/test/unit-testing)
