<script setup>
import AgentLab from '../.vitepress/theme/AgentLab.vue'
</script>

# 手写第一个 Agent

[第四篇的工具调用](../llm/loop)把一次查询结果交还给模型。现在调用次数事先未知，付款结果会决定下一轮的动作。我们把原来的两次请求放进循环，再给循环设出口。

## 读懂这份最小消息协议

| 字段 | 由谁产生 | 用途 |
|---|---|---|
| `role` | 程序 | 标识用户、助手或工具 |
| `tool` | 模型替身 | 提议的工具名 |
| `call_id` | 模型替身 | 让结果匹配到这一次请求 |
| `content` | 用户或工具 | 问题或观察值 |
| `answer` | 模型替身 | 提议结束 |

这是一套自定义字典，方便观察循环。真实 Responses 接口的调用项和 `function_call_output` 有自己的结构，不能把本例字典直接发送给供应商。

## 独立跑完三轮

第一次传入问题后，脚本返回 `c1`。执行器把支付结果追加到消息末尾。第二次只因末条内容为 `paid`，才发出 `c2`。

<<< @/../examples/agent_labs/a05_loop.py [agent_labs/a05_loop.py]

```text
{'role': 'tool', 'call_id': 'c1', 'content': 'paid'}
{'role': 'tool', 'call_id': 'c2', 'content': 'timeout'}
状态未知
```

第三轮读到 `timeout` 直接返回。`messages.append` 有两处，先保留助手的调用，再追加工具响应。只拼一段“已扣款”会丢掉调用关联。同一工具查两笔订单时，按名字匹配也会混淆结果。

## 如何从脚本升级到模型

保留循环，把 `model(messages)` 改为一个适配器。把模型返回的结构化调用翻译成内部动作，记录供应商的原始编号，再把执行结果按对应协议回填。若同时出现文本和未完成的调用，应先处理协议中的调用。对拒绝、输出截断和非法参数分别设置终态。

下面把小例子扩展到完整应用。选择 T30 观察为什么没有检索规则，再切换 A17 看看多了哪两步。

<AgentLab mode="loop" />

::: details 自测 · 删掉第二个 append 会怎样？
策略再次读到的是助手提议，示例没有 content 字段，会触发 KeyError。真实模型也没有拿到工具结果，无法据此选择下一步。
:::

::: details 面试追问 · 工具内部重试需要新的 call_id 吗？
同一次提议的重试仍关联原始编号。把每次执行尝试记作独立 attempt。模型重新提出调用时按新收到的编号处理。
:::

## 在消息进入下一轮之前做一次核对

模型一次只提出一个工具的情况下，可以把一次请求和一次结果配成一对。成功和失败都沿用同一个关联编号。若下一轮错误地收到上一次的支付结果，模型可能把 paid 当作发放状态继续查询。

```python [独立运行 · 在回填之前检查编号]
def accept(proposal, reply):
    key = proposal.get("call_id")
    if not key or reply.get("role") != "tool" or reply.get("call_id") != key:
        raise ValueError("结果与当前调用不匹配")
    return reply["content"]

call = {"call_id": "c2", "tool": "delivery"}
for key in ("c2", "c1"):
    try:
        print(accept(call, {"role": "tool", "call_id": key, "content": "timeout"}))
    except ValueError as error:
        print(error)
```

```text
timeout
结果与当前调用不匹配
```

这里只验证配对。实际接收模型消息时，还要分别校验提议结构与响应状态。同一条消息既包含文字又含工具调用时，不能仅凭文字宣布结束。若工具操作需要继续，先处理动作并回填。若该服务只支持单一调用，就明确拒绝多调用，避免漏掉其中一项。并行场景见[按编号回填](../llm/loop)。

## 自己动手

在 PyCharm 中运行 `agent_labs/a05_loop.py`。在调用处移除 `delivery`，保留 `payment`，观察输出。再将发放工具恢复。

::: details 展开参考解法与验收结果
第一次打印 `c1` 的结果后返回“未知工具”。恢复后可以看到 `c2` 和“状态未知”。可为这两个出口分别加断言。
:::

**从零实现一个 Agent** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [OpenAI 工具调用](https://developers.openai.com/api/docs/guides/function-calling/) · [LangChain Agents](https://docs.langchain.com/oss/python/langchain/agents)
