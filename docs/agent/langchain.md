# LangChain Agent 开发

“查一下这笔订单扣款了吗？”程序收到一个编号匹配、执行成功的工具回执，最后的回答却可能是错的。本章就用这一个故障学习 LangChain。做完以后，你应该能从一段消息历史还原真实发生了几次调用，能把订单绑定到本次请求，也能拦住证据不足的回答。

先用配套工程的 Python 3.12、LangChain 1.7.0 和 langchain-core 1.9.5。前两个实验都不需要模型账号。想自己从空文件开始，先按[实验环境](../reference#agent)准备解释器，第二个实验的四段代码可以依次写进一个文件。暂时没有电脑，也可以先在每个表格里遮住最后一列，预测下一条消息。

## 先把手写循环翻译成框架调用

在[手写循环](./loop)里，我们写了一个 `for`，每轮决定选工具还是回答。在这一节，`create_agent` 把模型、工具、运行时钩子装成可执行的图。图中有负责调用模型的节点和负责执行工具的节点。`invoke` 启动一次任务，返回最终状态。一次任务内，模型节点可能跑很多次。

| 手写时的动作 | LangChain 中的位置 | 仍需要你决定什么 |
|---|---|---|
| 初始化 `messages` | `agent.invoke({"messages": [...]})` | 入口允许什么输入，订单绑定给谁 |
| `choose(messages, offered)` | 聊天模型读消息，返回 `AIMessage` | 提供哪些工具，哪些结果要拒绝 |
| 读 `proposal["tool"]` | `AIMessage.tool_calls` 中的一项 | 允许 0 次、1 次还是多次，参数是否合法 |
| 执行并 `append(reply)` | 框架执行 `@tool` 函数并追加 `ToolMessage` | 工具内部的授权、超时和真实读取 |
| 回到下一轮 | 模型再次看到包含工具回执的消息 | 继续、回答或因预算用尽而停止 |
| 返回 `answer` | 本例末条 AI 消息没有新的调用 | 是否可以向用户展示，如何核对事实 |

如果你在旧代码里见过 `langgraph.prebuilt.create_react_agent`，本章按 [v1 迁移说明](https://docs.langchain.com/oss/python/migrate/langgraph-v1)采用 `langchain.agents.create_agent`。先把这条预置循环用明白。后面需要显式的审批、并行和恢复节点时，再动手定义自己的图。

## 实验一，先做出一个会答错的 Agent

在 PyCharm 中运行 `agent_labs/a09_langchain.py`。先读工具和 `responses` 两行，再读中间部分。试着找出“paid”由谁生成。

<<< @/../examples/agent_labs/a09_langchain.py [a09_langchain.py · 固定回放]

```text
本轮最后一条 human
本轮最后一条 tool
human A17 付了吗
ai 请求工具
tool paid
ai 已扣款
```

`@tool` 根据函数名、文档字符串和参数类型描述工具。模型看见描述后可以提议调用，真正的读取发生在 Python 函数里。`Script.bind_tools` 在这份回放中只是返回自己，跳过了供应商的工具绑定。第一条预设消息发起请求，第二条固定说“已扣款”。中间的 `paid` 是框架执行函数得到的。

`@before_model` 在每次进入模型前运行。输出前两行是这个钩子的打印，后四行才是最终历史。按 Java 服务常见的统计方式，一个 HTTP 请求可能对应一次 `invoke`、两次模型调用和一次工具执行。只记入口次数会漏掉后两项。

### 先让断言失败

把文件里 `call` 和用户问题中的 A17 都换成 B01。保留 `payment` 函数中的 A17。这个小函数只认识一个编号，其他编号一律返回 `unknown`。这里还没有接入完整应用的订单表。

```python [追加在 a09_langchain.py 末尾]
human, proposal, receipt, final = result["messages"]
call, = proposal.tool_calls
print(call["name"], call["args"], call["id"])
print(receipt.name, receipt.tool_call_id, receipt.content)
assert receipt.tool_call_id == call["id"]
assert final.content != "已扣款" or receipt.content == "paid"
```

```text
payment {'order': 'B01'} p1
payment p1 unknown
AssertionError
```

第一条断言通过，说明回执确实属于 p1。第二条断言失败，说明“已扣款”没有事实依据。这里的 `unknown` 既不能推出已支付，也不能推出未支付。换一个更会措辞的模型，仍然需要在展示之前检查这层含义。

::: details 为什么只看 result 的最后一条很难排查？
如果工具从未执行、执行报错、回执编号不匹配，或者模型忽略了正确回执，末条文字都可能相同。按提议、回执、结论的顺序检查，才知道该修执行器、消息拼接还是回答校验。
:::

## 实验二，从空文件接入可信订单

新建 `a09_verified.py`，或者打开同名配套文件。目标是让模型仍可选择动作，却无法把订单从 A17 换成别的编号。这个例子假设入口已完成身份与资源校验，只演示把绑定结果传入工具。真实查询还要按租户和资源约束取数。

### 1. 把订单从模型参数移到请求上下文

<<< @/../examples/agent_labs/a09_verified.py#tool [a09_verified.py · 第 1 段]

`Scope` 是本次调用的上下文。`ToolRuntime[Scope]` 由框架注入，模型声明中的输入参数现在是空对象。类比 Spring MVC，可以把它理解成由服务器提供的请求上下文。用户输入的文本、模型生成的 JSON 和服务端可信参数要分开。

| 放在哪里 | 本例存什么 | 存续范围 |
|---|---|---|
| `messages` | 问题、动作、回执、结论 | 本次图执行中不断追加 |
| `context` | 入口绑定的订单 | 本次 `invoke` 提供给工具和钩子 |
| 模型工具参数 | `{}` | 仅对应一次提议 |

`frozen=True` 限制了数据类字段被重新赋值。它不替代权限校验。这里也没有配置持久化，两次独立的 `invoke` 不应自行继承上次的订单。

### 2. 写一个会读取观察的本地聊天模型

<<< @/../examples/agent_labs/a09_verified.py#model [a09_verified.py · 第 2 段]

`BaseChatModel` 规定了聊天模型接口。`bind_tools` 在这里检查工具列表，`_generate` 负责给一次模型请求生成一条消息。`ChatGeneration` 包住一条候选，`ChatResult` 再承载候选列表。这个替身只生成一条候选，故意保留 `fixed=True` 让你随时重现错误。

第一次末条是用户消息，模型发出 `payment({}, id="p1")`。第二次末条是 `ToolMessage`，它会读取 `last.content`。此时把断点停在 `text = ...`，先看 `last.tool_call_id` 和 `last.content`，再单步执行。只改 `fixed`，同一份 B01 的工具结果就会导向两种回答。

### 3. 在工具执行前与答案展示前分别检查

<<< @/../examples/agent_labs/a09_verified.py#check [a09_verified.py · 第 3 段]

这道题只有一种合法流程。输入是一条用户消息，模型先提出一次无参数支付查询，再给一次确定回答。`after_model` 在模型节点结束后运行，此时工具还没有执行。第一轮如果要求退款、夹带订单号或提出两次读取，就会抛出 `ValueError`。第二轮再索要工具同样会被拦下。

`verify` 位于 `invoke` 之后。它先确认提议与成功回执的名字和编号，再核对内容。允许的输出只有两句，因此用精确映射即可。错误回执、未知格式、错误结论都返回“拦截”。应用收到这个内部信号，应改走核实流程，不把原文发给用户。

这份检查器针对固定四条消息的题目。接入多轮历史、多个工具或流式输出后，要按本轮调用编号收齐结果，再校验各项结论。若先把“已扣款”逐字流给用户，最后再检查就太迟了。对这类支付结论，可以先验证结构化状态码，再由程序渲染展示文案。

### 4. 组装并执行

<<< @/../examples/agent_labs/a09_verified.py#run [a09_verified.py · 第 4 段]

`context_schema=Scope` 描述上下文类型，`context=Scope(order)` 才在调用时传具体值。`system_prompt` 向模型说明回答约定。`recursion_limit` 为图执行步数设上限，它和模型请求次数、工具次数是三种不同的计数。精确的一次查询约束由上面的 `guard` 实现。

```text
B01 p1 unknown 已扣款 → 拦截
A17 p1 paid 已扣款 → 已扣款
B01 p1 unknown 状态未知 → 状态未知
```

三次都是两次模型生成、一次工具执行。第一行和第三行的回执完全相同。分歧发生在第二次模型生成，观察值既要影响模型，也要供应用独立验算。

::: details 自己动手 · 在不改工具的情况下制造错配
把下列代码追加到文件末尾。先看消息序列，再复制一条换掉编号。保持内容不变，验算仍须失败。

```python [追加验证 · p1 被写成 p2]
answer, history = ask(Reader(), "A17")
print([m.type for m in history])
wrong = history[2].model_copy(update={"tool_call_id": "p2"})
print(answer, verify([*history[:2], wrong, history[3]]))
```

```text
['human', 'ai', 'tool', 'ai']
已扣款 拦截
```

再把 `Reader` 的空参数改成 `{"order": "B01"}`，在工具函数体打断点。这次 `guard` 应抛出异常，断点一次也不会命中。
:::

## 实验三，换成提供方适配器

上一节的 `Reader` 在本地构造消息。要知道真实客户端怎样把工具定义、回执和编号放进 HTTP 请求，需要再过一层适配器。

| 接入方式 | 交给模型什么 | 谁组织下一步 |
|---|---|---|
| [原生选路](./retrieval) | 每轮一份已核实的事实和候选工具 | `investigate` 独立请求 Responses 并计算最终结论 |
| [手写历史回填](./loop) | 调用项目和带 `call_id` 的输出项目 | 自己构造下一次 Responses 输入 |
| `create_agent` 配 `ChatOpenAI` | LangChain 消息与工具定义 | 图负责循环，适配器负责转换供应商协议 |

这是选修。基础依赖没有包含 `langchain-openai`。在 PyCharm 单独建一个 Python 3.12 虚拟环境，先按工程的 `requirements.txt` 准备依赖，再用 Python Packages 搜索 `langchain-openai`，选择本例验证过的 `1.8.11`。只给 `a09_provider.py` 选这个解释器。

右键运行 `agent_labs/a09_provider.py`。这里显式选择 Chat Completions，给同步客户端装入内存 HTTP 替身。没有发送在线请求。模型提供方的响应仍是合成的，工具描述生成、请求序列化、调用解析、实际执行与二次请求都走真实库。

::: details 展开完整适配器实验 · 和 a09_verified.py 放在同一目录
<<< @/../examples/agent_labs/a09_provider.py [a09_provider.py · 本地拦截两次 HTTP 请求]
:::

```text
A17 已扣款 [['system', 'user'], ['system', 'user', 'assistant', 'tool']]
B01 状态未知 [['system', 'user'], ['system', 'user', 'assistant', 'tool']]
```

第一次请求的工具参数中没有 `runtime` 或 `order`。第二次多了助手的提议与工具回执，字段是 `tool_call_id`。`system` 出现在发送给模型的请求里，前面检查的图状态仍从 `human` 开始。两边统计消息条数时先弄清观察位置。

::: details 可选在线接入 · 仅使用教学订单，调用可能计费
如需单独试跑，在同一目录新建文件，仅给这个文件的运行配置设置 `TUTORIAL_LIVE=1`、`OPENAI_API_KEY`、`OPENAI_MODEL`。选支持 Chat Completions 和工具调用的模型。保留 `ask` 的工具、钩子与验算，替换传入的聊天模型即可。

```python [单独文件 · 仅显式开启后才发请求]
import os

from langchain_openai import ChatOpenAI
from a09_verified import ask

if os.getenv("TUTORIAL_LIVE") == "1":
    model = ChatOpenAI(model=os.environ["OPENAI_MODEL"], timeout=15,
                       max_retries=0, use_responses_api=False)
    print(ask(model, "A17")[0])
```

正常路径会把合成问题和工具状态发给模型。模型可能直接回答、输出不同措辞或要求多次查询。先判断是 `guard` 拒绝了动作、`verify` 拦截了措辞，还是客户端请求失败。本章只验证离线路径，无法据此判断真实模型的选路质量或费用。
:::

## 学完以后能独立改什么

给工具增加一个本地教学编号 U50，返回 `unpaid`。让它在正常路径展示“尚未扣款”。保留 B01 的 `unknown` 和故意说错的第一行，不允许把所有非 paid 都解释成未付款。

::: details 参考解法与验收
工具把 A17 和 U50 映射到 `paid`、`unpaid`，其他返回 `unknown`。在 `Reader` 的观察分支增加 `unpaid` 对应的回复，更新 `system_prompt` 和 `verify` 的允许映射。先改工具再跑，旧验算应拦截新值。补齐之后 U50 才能通过，B01 仍只能展示“状态未知”。若也要验证第三个实验，记得同步更新它的合成响应。
:::

下一步看[中间件](./middleware)。同一个动作在不同用户的工具列表里是否出现，以及模型越过列表提出调用后如何拒绝，都要有独立的检查。

**LangChain 与 LangGraph 入门** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [LangChain Agents](https://docs.langchain.com/oss/python/langchain/agents) · [工具运行时](https://docs.langchain.com/oss/python/langchain/tools) · [中间件](https://docs.langchain.com/oss/python/langchain/middleware/overview) · [ChatOpenAI](https://docs.langchain.com/oss/python/integrations/chat/openai) · [单元测试](https://docs.langchain.com/oss/python/langchain/test/unit-testing)
