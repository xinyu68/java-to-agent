# LangChain Agent 开发

从最常见的结果开始。用户选中 A17，程序问“付了吗？”支付工具返回 `paid`。在[上一版手写循环](./loop)里，我们显式写了 `for`。用 LangChain 时，下面几行就是调用者看见的全部动作。

```python [配套工程 · 一次成功的付款查询]
from agent_labs.a09_langchain import automatic

messages = automatic("A17")
for message in messages:
    print(type(message).__name__, repr(message.content))
```

```text
HumanMessage 'A17 付了吗'
AIMessage ''
ToolMessage 'paid'
AIMessage '已扣款'
```

`type(message).__name__` 显示对象类型，`repr` 让空字符串的引号也可见。第一条来自人。第二条虽然没有文字，仍有一份**准备调用哪个函数、参数是什么**的清单，存在 `tool_calls` 属性里。第三条是函数实际返回的值。只有第四条才是模型想让人看到的话。

```python [接上段 · 查看第二条消息]
proposal = messages[1].tool_calls[0]
print(proposal["name"], proposal["args"], proposal["id"])
print(messages[2].tool_call_id)
```

```text
payment {'order': 'A17'} p1
p1
```

两个 `p1` 让一条提议和它的回执配成一对。`automatic` 的模型是本地脚本，事先准备好两条模型消息，查询函数则由真实的 LangChain 执行。创建时 `create_agent` 接受模型和可用工具，返回一个能执行循环的对象。调用时 `invoke` 送入初始消息，一次调用可以在内部来回多次。

本页沿用第一章的两笔独立教学记录，B01 付款信息未知。综合服务中另一个同号订单归 Bob，Alice 不能查询。这里不使用那张表。

## 没选订单之前，不启动框架

下表把三次请求放在一起。入口继续使用[选择函数](./intro)，只在有目标时开始一段新查询。`manual` 和 `automatic` 都在本页下方给出。对照代码只接受这里固定的四条消息，末列数的是配对后的工具回执。它不具备处理任意模型输出或多次调用的能力。

| 页面选择 | 交给循环的第一条消息 | 交付给用户 | 付款回执 |
|---|---|---|---|
| 两笔都没选 | 无 | 请先选择订单 | 0 |
| A17 | A17 付了吗 | 已扣款 | 1 |
| 改为 B01 | B01 付了吗 | 无法确认付款 | 1 |

::: details 同一份入口，逐行对照手写版和框架版
`run` 是传入的执行函数。结果按顺序拆成四个对象。`call, = ...` 要求恰好一项工具提议。这里核对编号和参数发生在读取之后，只能检查交付结果。真正的访问控制要放在读取之前，后半页会用可信上下文限制目标。

<<< @/../examples/agent_labs/a09_compare.py [agent_labs/a09_compare.py]

```text
manual ('请先选择订单', 0)
automatic ('请先选择订单', 0)
manual ('已扣款', 1)
automatic ('已扣款', 1)
manual ('无法确认付款', 1)
automatic ('无法确认付款', 1)
```
:::

## 第二个订单，为什么模型原话和交付结果不同

用户问“B01 付了吗？”支付工具确实执行成功，回执编号也和请求一致。页面上却出现一句错误的“已扣款”。为什么换上 LangChain 还是会答错？

先看框架要解决的事情。上次我们自己维护消息、执行工具、把结果放回列表，再请模型回答。LangChain 提供了一套消息类型和现成的执行循环。**框架把工具的结果送回模型，应用仍要核实模型说的话有没有依据。** 本章会让两种写法遇到同一个错误，再一步步找到拦截位置。

## 先把一段对话展开

下面是一段任务中真正保存的四条消息。第一列是对象的类型，后一列是它携带的重要信息。为了稳定地重现错误，这次用本地脚本扮演模型，故意让它不看回执就回答。

| 顺序 | 消息对象 | 主要内容 | 谁产生它 |
|---|---|---|---|
| 1 | `HumanMessage` | B01 付了吗 | 应用把用户问题装进消息 |
| 2 | `AIMessage` | 希望调用 `payment`，订单 B01，编号 p1 | 模型第一次回复 |
| 3 | `ToolMessage` | 调用 p1 成功，内容 `unknown` | 工具执行器 |
| 4 | `AIMessage` | 已扣款 | 模型第二次回复 |

读到第 2 条时，程序还没有访问支付系统。第 3 条里同时存在两种状态，`success` 表示调用正常返回，`unknown` 表示这条教学记录无法确认扣款。第 4 条已经没有工具请求，循环按约定停止。**错误发生在第 3 条到第 4 条之间。**

两次模型调用加一次工具执行，共用一次 `agent.invoke(...)`。这个入口类似 Java 服务对外提供的一个方法，方法内部可以多次调用其他服务。

正文使用 Python 3.12、LangChain 1.7.0 和 langchain-core 1.9.5。前两个例子都不需要模型账号。可选运行环境见[配套工程](../reference#agent)。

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

如果你在旧代码里见过 `langgraph.prebuilt.create_react_agent`，本章按 [v1 迁移说明](https://docs.langchain.com/oss/python/migrate/langgraph-v1)采用 `langchain.agents.create_agent`。先把这条预置循环用明白。后面需要显式的审批、并行和恢复节点时，[LangGraph](./graph)会把这些步骤展开。

## 同一个问题，循环放在哪儿？

先看两个入口，暂时把 `script(order)` 理解成会按顺序回复两条固定消息的模型。`payment` 是真正执行的本地 Python 函数。下面这五行摘自完整示例。

```python [框架版本的入口 · 依赖下方定义]
def automatic(order):
    agent = create_agent(script(order), tools=[payment])
    question = HumanMessage(content=f"{order} 付了吗")
    result = agent.invoke({"messages": [question]}, config={"recursion_limit": 8})
    return result["messages"]
```

- `create_agent` 把模型与可调用的工具装配在一起。执行到这一行，模型还没有回答问题。
- `HumanMessage(content=...)` 把文本变成带角色的消息。字典中的 `messages` 是列表，因为稍后还要追加提议、回执和答案。
- `agent.invoke` 启动图。模型如果返回工具请求，框架会根据工具名找到对应函数，把回执追加到消息里，再进入模型节点。这个例子里第二次回复没有工具请求，图便结束了。
- 返回值是状态字典。读取 `result["messages"]` 拿到的是整个消息列表。`[-1].content` 只看最后一句，会错过判断依据。

### 一份能直接运行的对照代码

`@tool` 把普通函数包装成带有名称、说明和参数模式的工具。这里函数名是 `payment`，文档字符串说明用途，`order: str` 指明订单参数。`Script` 继承框架的回放模型，`bind_tools` 只返回它本身。真实提供方如何收到工具定义，见本页最后的选修。

<<< @/../examples/agent_labs/a09_langchain.py [agent_labs/a09_langchain.py]

```text
A17 manual p1 p1 paid 已扣款
A17 automatic p1 p1 paid 已扣款
B01 manual p1 p1 unknown 已扣款
B01 automatic p1 p1 unknown 已扣款
```

每行的两个 p1 分别来自提议的 `id` 和回执的 `tool_call_id`。每次运行都是独立任务，所以这里可以重复使用 p1。前两行的观察 `paid` 能证明“已扣款”，后两行的 `unknown` 只能支持“状态未知”。

### 手写版本里最容易忽略的三行

1. `call, = reply.tool_calls` 是单元素解包，逗号表示从列表里取出唯一的一项。这个小循环只处理一个调用，多个调用会在这里失败。
2. `payment.invoke(call)` 收到了完整的工具调用对象。框架按里面的 `args` 执行函数，并用 `id` 包出带编号的 `ToolMessage`。若只给普通参数字典，得到的可以只是函数返回的字符串，不能直接当一条已配对的消息使用。
3. `history.append(...)` 让第二次调用能看见工具结果。回放模型**能看到**结果，却按预设脚本固定回答。换成 `create_agent` 只改变谁负责循环，四条消息的业务含义完全相同。

这里的手写版还检查了建议中的订单号。框架版只注册了工具，暂时没有这道业务校验。两条轨迹在固定样本上一致，不能据此认为它们对恶意参数有相同的处理。下一段直接把订单号移出模型可填写的参数。

::: details 为什么同样写 invoke，返回值却有三种？
调用 `model.invoke(history)` 得到一条模型消息，`payment.invoke(call)` 在这里得到工具消息，`agent.invoke(...)` 得到包含历史的任务状态。读代码时先看点号左边的对象。排查问题时，再按提议、回执、结论的顺序检查。
:::

## 怎样让 B01 的错误结论出不了门？

第二个例子仍然只查一次付款。业务入口已经核对了身份和目标订单。模型只需要知道有一个叫 payment 的工具，不能自行指定要查的订单。下面四段按 `agent_labs/a09_verified.py` 的源码顺序展开，配套文件可直接运行。

### 1. 把订单从模型参数移到请求上下文

<<< @/../examples/agent_labs/a09_verified.py#tool [a09_verified.py · 第 1 段]

`Scope` 是本次调用的上下文。`ToolRuntime[Scope]` 由框架注入，模型声明中的输入参数现在是空对象。类比 Spring MVC，可以把它理解成由服务器提供的请求上下文。用户输入的文本、模型生成的 JSON 和服务端可信参数要分开。

| 放在哪里 | 本例存什么 | 存续范围 |
|---|---|---|
| `messages` | 问题、动作、回执、结论 | 本次图执行中不断追加 |
| `context` | 入口绑定的订单 | 本次 `invoke` 提供给工具和钩子 |
| 模型工具参数 | `{}` | 仅对应一次提议 |

`frozen=True` 限制了数据类字段被重新赋值。它不替代权限校验。这里也没有配置持久化，两次独立的 `invoke` 不应自行继承上次的订单。

### 2. 模型怎样读取上一条观察？

<<< @/../examples/agent_labs/a09_verified.py#model [a09_verified.py · 第 2 段]

`BaseChatModel` 规定了聊天模型接口。`bind_tools` 在这里检查工具列表，`_generate` 负责给一次模型请求生成一条消息。`ChatGeneration` 包住一条候选，`ChatResult` 再承载候选列表。这个替身只生成一条候选，故意保留 `fixed=True` 让你随时重现错误。

第一次末条是用户消息，模型发出 `payment({}, id="p1")`。第二次末条是 `ToolMessage`，它会读取 `last.content`。`fixed=False` 时，B01 的 `unknown` 被映射为“状态未知”。`fixed=True` 时，前半个条件已经成立，无论收到什么内容，都会固定输出“已扣款”。同一份工具结果由此产生了两种不同回答。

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

## 三种看上去相似的错误，拦截点各不相同

| 故障 | 有没有真的读取订单 | 能定位到哪里 |
|---|---|---|
| 模型在本应为空的参数中夹带 `order` | 没有 | `guard` 在工具执行前拒绝 |
| 请求 p1，回执错写成 p2 | 已读，无法与提议配对 | `verify` 拒绝错误关联 |
| 回执 p1 且 `unknown`，模型仍说已扣款 | 已读，配对也正确 | `verify` 拒绝没有依据的结论 |

::: details 同一条回执，只改编号会发生什么？

```python
from agent_labs.a09_verified import Reader, ask, verify

answer, history = ask(Reader(), "A17")
print([m.type for m in history])
wrong = history[2].model_copy(update={"tool_call_id": "p2"})
print(answer, verify([*history[:2], wrong, history[3]]))
```

```text
['human', 'ai', 'tool', 'ai']
已扣款 拦截
```

`model_copy` 得到新对象，原来的回执保持不变。`*history[:2]` 展开前两条，接着放入错误回执和原结论。这样两次校验之间只有一个字段不同。
:::

## 选修 · 框架把哪些消息发到了 HTTP 层？

上一节的 `Reader` 在本地构造消息。要知道真实客户端怎样把工具定义、回执和编号放进 HTTP 请求，需要再过一层适配器。

| 接入方式 | 交给模型什么 | 谁组织下一步 |
|---|---|---|
| [原生选路](./retrieval) | 每轮一份已核实的事实和候选工具 | `investigate` 独立请求 Responses 并计算最终结论 |
| [手写历史回填](./loop) | 调用项目和带 `call_id` 的输出项目 | 自己构造下一次 Responses 输入 |
| `create_agent` 配 `ChatOpenAI` | LangChain 消息与工具定义 | 图负责循环，适配器负责转换供应商协议 |

这是选修。基础依赖没有包含 `langchain-openai`。在 PyCharm 单独建一个 Python 3.12 虚拟环境，先按工程的 `requirements.txt` 准备依赖，再用 Python Packages 搜索 `langchain-openai`，选择本例验证过的 `1.8.11`。只给 `a09_provider.py` 选这个解释器。

`agent_labs/a09_provider.py` 这里显式选择 Chat Completions，给同步客户端装入内存 HTTP 替身。没有发送在线请求。模型提供方的响应仍是合成的，工具描述生成、请求序列化、调用解析、实际执行与二次请求都走真实库。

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

## 未付款和未知有什么区别？

假设支付服务以后能明确返回 `unpaid`。它可以支持“尚未扣款”，与 `unknown` 的“暂时无法确认”含义不同。只有服务已经明确区分这两种返回值，模型提示、读取观察的分支、应用校验映射和测试样例才有依据增加第三种结果。当前校验器遇到未约定的值会拦截，避免把未知一概展示成“尚未扣款”。

下一步看[中间件](./middleware)。同一个动作在不同用户的工具列表里是否出现，以及模型越过列表提出调用后如何拒绝，都要有独立的检查。

**LangChain 与 LangGraph 入门** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [LangChain Agents](https://docs.langchain.com/oss/python/langchain/agents) · [工具运行时](https://docs.langchain.com/oss/python/langchain/tools) · [中间件](https://docs.langchain.com/oss/python/langchain/middleware/overview) · [ChatOpenAI](https://docs.langchain.com/oss/python/integrations/chat/openai) · [单元测试](https://docs.langchain.com/oss/python/langchain/test/unit-testing)
