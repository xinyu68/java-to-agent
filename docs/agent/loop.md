<script setup>
import AgentLab from '../.vitepress/theme/AgentLab.vue'
</script>

# 手写第一个 Agent

## 先把两步走完

回到“昨天那笔付了吗”。这次看一个短版本，先不接大模型。把模型可能给出的两句建议写成列表 `["payment", "answer"]`，依次表示“去查付款”和“现在回答”。每次拿一条建议，根据当时积累的事实决定能否执行。用列表回放，第一次读就能知道循环会走几圈。

下面的 `target` 来自[第一章的选择函数](./intro)。它收到可见列表和点选的编号，返回两个值。有两笔但未选择时，返回 `None` 和追问。有唯一目标时，返回订单号和说明。`read` 是函数参数，只有执行 `read(order)` 才会真正查询。`proposals[:3]` 最多取前三条建议。`reads` 是本次查过的订单，下一次请求会新建。

<<< @/../examples/agent_labs/a05_short.py#walk [a05_short.py · 循环]

示例约定 `paid` 表示已扣款，`unknown` 表示无法确认。这里没有用于写入的工具。后面四行都用这两条固定的教学记录。

<<< @/../examples/agent_labs/a05_short.py#show [a05_short.py · 数据和入口]

```text
('请先选择订单', [])
('已扣款', ['A17'])
('无法确认付款', ['B01'])
('停止重复查询', ['A17'])
```

| 第二行怎样算出来 | `order` | `status` | `reads` |
|---|---|---|---|
| 选择已确认，尚未进循环 | A17 | `None` | 空列表 |
| 第一次拿到 `payment`，调用一次函数 | A17 | `paid` | A17 |
| 第二次拿到 `answer`，返回上一轮的事实 | A17 | `paid` | 仍然只有 A17 |

第四行第二次遇到 `payment`，此时 `reads` 已经有一项，程序在再次查询之前结束。第三行用户换成了 B01，循环从空白状态开始，不能沿用 A17 的 `paid`。如果一开始就给 `answer`，没有付款依据，仍只能说无法确认。

::: details 可选运行 · 文件之间有什么依赖
在配套工程的 PyCharm 运行配置中选择模块 `agent_labs.a05_short`，工作目录取工程根目录。若只想读一个文件，把下面导入 `target` 的那一行理解为第一章的函数定义即可。脚本全程不联网。

<<< @/../examples/agent_labs/a05_short.py [agent_labs/a05_short.py]
:::

## 从固定提议换到能看见回执的选择器

用户问“T30 到账了吗”。支付服务返回 `paid`，你现在能回答“到账了”吗？还不能。你需要再查发放。如果下一次读取超时，继续猜测、重复查询、结束并说明未知，三种处理的成本和风险都不同。

[第四篇的工具调用](../llm/loop)有一次查询和一次回填。这里把请求次数交给循环控制。下面先看三次决策和两次读取怎样交替，再看同样的观察怎样经过 SDK。前三段是同一个 Python 3.12 文件的连续部分，文末另有整份代码。

## 第一步，约定模型能提出哪两种建议

`a05_loop.py` 用普通函数模拟模型，方便每次重复同一个故障。它只看末条消息，后面可以替换为读取整段历史的实现。

<<< @/../examples/agent_labs/a05_loop.py#protocol [a05_loop.py · 策略和校验]

| 收到的数据 | 用途 | 谁负责解释 |
|---|---|---|
| `{"tool":"payment","call_id":"c1"}` | 请求读取付款状态 | 执行器检查这个动作能否执行 |
| `{"role":"tool","call_id":"c1","content":"paid"}` | c1 查到了扣款 | `accept` 先配对，策略再看内容 |
| `{"answer":"状态未知"}` | 建议结束 | 循环返回，上层决定是否可展示 |

`call_id` 标记一次提议。即使同一工具调用两次，编号也要区分。它与订单号、一次 HTTP 请求的追踪号、工单幂等键各有用途。这里的 `c1`、`c2` 只要求在本次循环内唯一。

如果末条工具消息的内容是 `empty`，`model` 会提示还要查规则。为便于看清回填，本节只提供支付和发放两个动作。[接入知识库](./retrieval)再实现第三个动作。

## 第二步，把策略、授权和执行分开

<<< @/../examples/agent_labs/a05_loop.py#run [a05_loop.py · 主循环]

这段代码相当于给一个 Java 服务传入三个接口实现。`available` 返回这一轮开放的操作，`choose` 根据消息提出建议，`invoke` 才去访问数据。`order` 从入口传给执行器，模型选择工具时无法另换订单。三个函数都是本地可信的适配层，模型只产生数据。

沿着循环找三个容易写错的位置。

1. **请求前**重新计算 `offered`。即使选择器根本不看它，程序也会拒绝未开放的动作。`used` 拦截重复编号，不能用它判断两次不同编号的读取是否重复。
2. **读取前**保存助手提议。末尾两次 `append` 中间有一次执行。校验失败就抛异常，未配对结果不会进入下一轮。这里允许最多一个动作，混合回答和动作的自定义字典会失败。
3. **返回时**把回答和历史分开。这里的 `messages` 是末次决策的输入，尚未包含最终回答。`limit` 限制进入循环的次数，收尾也消耗一次。下一章会进一步校验工具参数和当前权限。

## 第三步，喂给它会超时的订单

<<< @/../examples/agent_labs/a05_loop.py#demo [a05_loop.py · 最后放入两条数据和入口]

`timeout` 在这里是模拟下游返回的状态码。要观察真正等待中的超时，见[执行控制](./limits)。

```text
{'role': 'user', 'content': 'T30 到账了吗'}
{'call_id': 'c1', 'tool': 'payment', 'role': 'assistant'}
{'role': 'tool', 'call_id': 'c1', 'content': 'paid'}
{'call_id': 'c2', 'tool': 'delivery', 'role': 'assistant'}
{'role': 'tool', 'call_id': 'c2', 'content': 'timeout'}
状态未知
```

每次进入 `choose`，它看到的都是前几轮积累的消息。第一次只看到输出的第 1 行。第二次看到第 1–3 行。第三次才看到第 1–5 行。每轮的输入由相同的前缀和新增的一对消息组成。

| 第几次决策 | 本轮最后看到什么 | 这轮做什么 | 累计执行工具 |
|---|---|---|---|
| 1 | 用户问题 | 申请 c1，追加扣款回执 | 1 |
| 2 | c1 为 paid | 申请 c2，追加发放回执 | 2 |
| 3 | c2 为 timeout | 结束，状态未知 | 2 |

如果 `limit=2`，支付和发放照样都查过，最后却得到“达到上限”。还差一次模型读取观察的机会。如果产品规定发放超时必须转人工，可以直接由程序结束，省去第三次请求。

## 第四步，故意把第二次回执贴错

下面这个回放刻意让第二次读取也带着 c1。`watch` 记录模型每次看见多少条消息，`corrupt` 记录工具调用并模拟编号错误。它们分别包住原来的策略和执行器。

```python [配套工程 · 回执错配]
from agent_labs.a05_loop import model, observe, run

sizes, reads = [], []


def watch(messages, offered):
    sizes.append(len(messages))
    return model(messages, offered)


def corrupt(order, call):
    reads.append(call["tool"])
    reply = observe(order, call)
    if call["call_id"] == "c2":
        reply["call_id"] = "c1"
    return reply


try:
    run("T30", watch, lambda _: ("payment", "delivery"), corrupt)
except ValueError as error:
    print(error, sizes, reads)
```

```text
回执编号不匹配 [1, 3] ['payment', 'delivery']
```

工具已经读了两次。错误发生在 `accept`，所以模型只见过长度 1 和 3 的消息。若把校验移到循环结束后，第三次决策可能已引用错误证据。这里直接失败，外层可以记录关联号和原因，向用户说明无法确认。不要把异常当作“没有发放”。

| 第二次提议之后 | 实际读取 | 模型看到的历史长度 | 停在哪里 |
|---|---|---|---|
| c2 带回 timeout | 两次 | 1、3、5 | 第三次决策回答“状态未知” |
| c2 错带 c1 | 两次 | 1、3 | `accept` 拒绝回执 |
| 当轮不允许 delivery | 一次 | 1、3 | `PermissionError`，没有访问发放系统 |

::: details 可选 · 一次复制完整的手写循环，只有标准库依赖

<<< @/../examples/agent_labs/a05_loop.py [a05_loop.py]
:::

## 换成 Responses 协议，哪些代码要变

前面是课堂协议。配套的 `try_order_messages.py` 使用第四篇的本地 HTTP 替身，不用配置密钥。`with_history` 中的 `items` 保存待发给供应商的输入。`response.output` 中可能有多个不同类型的项目。

<<< @/../examples/try_order_messages.py#history [try_order_messages.py · 同一段对话]

- `select_read` 是本篇的零参数工具检查器，只接受一个已开放的调用和空参数对象。拒答、未完成、未知工具与不支持的输出都不会触发读取。
- 发回的是完整的输出项目与一条 `function_call_output`。关联字段用 `call_id`，不能填输出项目自身的 `id`。保留同轮的其他必要项目，例如推理项目。不同模型对无状态续传的要求可能不同，这个回放仅生成调用项目和最终文本。
- 收到文字与工具并存的完整响应时，先处理调用。只有没有调用且通过状态检查时才取文本。这里验证传输和配对，[LangChain 实验](./langchain)会再验证文本能否由事实推出。

::: details 展开本地 HTTP 回放，看看它实际检查了哪些字段
<<< @/../examples/try_order_messages.py#replay [try_order_messages.py · 合成响应]

`client_for` 用 `httpx2.MockTransport` 把序列化后的请求交给 `reply`。`action` 构造空参数的调用项，`envelope` 来自第四篇，负责包装成 SDK 可解析的响应。这里的断言是对教学样本的检查。运行时对不可信输入的校验写在上面的程序里。
:::

控制台首行应为 `状态未知 [1, 3, 5]`。后面的 `wait` 和 `blocked` 来自[另一组实验](./retrieval)。那里每次都把已确认的事实整理成一份新问题，模型只选一个动作，最后由程序作结论。它没有继续上一段对话，不能把这种独立选路和需要原编号回填的会话混写。

下图的完整应用会先检查订单可见性，所以 T30 在这里多一次读取。A17 的发放查询成功且为空，才需要继续查条款。

<AgentLab mode="loop" />

::: details 同一请求内工具重试需要新的 call_id 吗？
同一次提议沿用原编号，每次执行尝试单独记录 attempt。模型重新提出调用时才处理新编号。写操作要另做业务幂等。
:::

**从零实现一个 Agent** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [OpenAI 工具调用](https://developers.openai.com/api/docs/guides/function-calling/) · [LangChain Agents](https://docs.langchain.com/oss/python/langchain/agents)
