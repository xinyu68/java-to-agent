# 执行工具与回填结果

模型已经给出 `read_document(7)`。下一次模型调用必须知道它刚才请求了什么、程序执行得到什么。这一轮有三个参与者。模型提出读取要求，后端决定是否查询，模型收到回填后才有原文可用。

## 追踪一个调用编号

下方固定了模型第一次的返回，模拟数据库里还有另一位用户的文档 8。Alice 选 7，数据库用 `("alice", 7)` 这对值查出正文。

<<< @/../examples/labs/l12_loop.py [labs/l12_loop.py]

```text
3 call_7
{"body": "支持分页。"}
```

第一项是用户的问题，第二项是模型提出的动作，第三项才是程序读取的事实。`extend` 将项目逐个并入输入，`append` 添加一个新的工具结果。误用 `append(first)` 会多套一层列表。直接回填“查询成功”也不够，模型仍然看不到正文。

## 放回实际的 Responses 调用

把 `items` 看成即将交给下游的一个有序列表。模型首轮先返回一个 `reasoning` 项，然后给出 `id=fc_demo`、`call_id=c9` 的读取。这里的 c9 与前一段的 call_7 属于两次独立回放，各自只在当前轮次内配对。

| 执行位置 | 此时的 items | 允许发生的操作 |
|---|---|---|
| 发第一轮 | 用户输入 | 等待结果，暂不查库 |
| 通过 `select_call` | 用户输入 | 按请求身份读取选定文档 |
| `extend(first.output)` | 用户、原推理项、原调用项 | 组织带 `c9` 的回填 |
| `append(feedback(...))` | 用户、原推理项、原调用项、回填 | 发第二轮，关闭工具 |

## 先看一次完整调用的输出

`answer` 像一个能分次交付结果的异步函数。它用 `yield` 依次交出一对值，`async for kind, data` 每轮接一对。`kind` 说明这是新增文字还是完成通知，`data` 保存对应内容。等待读取和接收流的代码放在 `async def` 里，脚本末尾用 `asyncio.run(main())` 启动。

这一段可以在[配套工程](../reference#llm)根目录作为普通 Python 文件运行。`offline_client` 让 SDK 读取本地回包，默认调用编号是 `call_demo`。上表中的 `c9` 用于下面单独的测试。这里的 `lookup` 只返回固定的演示资料，实际服务还会按身份查库。

```python [read_once.py · 离线回放]
import asyncio

from qa.answer import answer
from qa.offline import offline_client
from qa.protocol import Question


async def lookup(doc_id):
    print("读取", doc_id)
    return "接口查询支持分页。"


async def main():
    request = Question(doc_id=7, question="接口支持分页吗？")
    async with offline_client() as client:
        async for kind, data in answer(client, "demo", request, lookup):
            if kind == "chunk":
                print(kind, data["text"])
            elif kind == "done":
                print(kind, data["doc_id"], data["tokens"])


asyncio.run(main())
```

```text
读取 7
chunk 接口查询
chunk 支持分页。
done 7 218
```

两轮请求只读取了一次文档。中间两行拼出一句话。最后的 `7` 是文档编号，`218` 是两份模拟回包里标注的用量之和，第一轮 90，第二轮 128。它不能用来估算真实费用。

::: details 对照工程里 answer 的完整函数
这段取自 `qa/answer.py`，沿用该模块顶部的导入。沿着 `first → call → body → items → stream` 就能找到上表对应的五个位置。后半段负责[核对流式事件](./stream)，服务端如何消费结果见[综合实战](./workshop)。

<<< @/../examples/qa/answer.py#two_calls [qa/answer.py · 两轮请求]
:::

## 回填时为什么看见了转义字符

<<< @/../examples/qa/protocol.py#feedback [qa/protocol.py · 回填结构]

`feedback` 用 `json.dumps` 把正文对象编码为一个字符串，放到 `output` 字段中。HTTP 客户端随后才序列化整个请求。若在调试器里看到 `"output": "{\"body\": ...}"`，先检查反序列化一次能否拿到正文对象。对字符串再做一次 `dumps` 会迫使对方多解一层。

`common` 每轮都含模型、指令、工具定义和 `store=False`。本例手动传回完整输出列表。对于需要保留推理项的模型，按接口要求携带相应的加密内容，保留原项，不要自己构造或展示内部推理。第二轮禁用工具，最多查一次，再生成结果。

::: details 两份 SDK 请求里有哪些字段
`test_reasoning_and_feedback` 的第一轮回包多了一项推理记录。第二轮直接捕获 SDK 发出的请求，按顺序解包成 `user, reasoning, call, result`。

<<< @/../examples/tests/test_qa.py#capture [tests/test_qa.py · 出站请求断言]

如果 `seen` 只剩一次，先查第一轮终态、调用编号和权限。`test_invalid_tool` 中有个编号 2 的反例。即使 Alice 同时拥有 1 和 2，问题只选了 1，也应在读取前停止。此时一轮请求、零读取才算通过。
:::

## 如果卡在第二次请求

先检查工具结果的 `call_id` 是否一一对应，再查是否遗漏首轮输出项。若调用日志里只有第一次请求，可能是本地参数校验未通过。若查库超时，停止并返回“当前无法确认”，不要伪造一份空文档让模型继续回答。

::: details 为什么不能把查询返回的正文再当作一条用户问题发送？
这样会丢失工具请求与结果的对应关系，也可能让模型误解材料的来源。使用对应协议的回填类型，并继续把内容视作不可信数据。
:::

::: details 如果在工具执行后、返回模型前进程重启怎么办？
先说清当前示例没有持久化。只读能力可在重新鉴权后重查。将来若有写操作，需要保存任务和动作的执行状态，使用业务幂等键核验结果，不能只靠模型生成的调用编号去重。
:::

## 并行读两篇，先完成的结果属于谁

这里讨论同时查询两篇的情况。原服务继续限制一次读取。假设两份文档都已授权，模型先请求 `a → 7`，再请求 `b → 8`。第 8 篇更短，先完成。若拿完成顺序去和请求顺序做 zip，两份正文就会交换。

<<< @/../examples/try_llm_limits.py#parallel [try_llm_limits.py · 批量回填]

`try_llm_limits.py` 中异步读 7 时让出一次执行权，读 8 先结束。屏幕上先是完成顺序，后面是实际回填的关联关系。

```text
[8, 7] [('a', '支持分页'), ('b', '上限五十条')]
```

`TaskGroup` 退出前会等待组内任务。若一项抛出普通异常，组内其他任务会被取消并等待收尾，失败以异常组传播。这里选择整批失败，调用方要处理异常，不能假设已发给外部的操作也能撤销。原始工具参数仍应先通过严格模型校验，读库时再按身份过滤。

::: details 只允许 7 时，先完成的 8 还会泄露吗
批次要求 7 和 8，允许集合只有 7 时，整批在创建任务前抛出 `PermissionError`，两个读取函数都没进入。若调用 ID 重复，会更早抛出 `ValueError`。这两条分支由 `tests/test_llm_limits.py` 中的 `test_feedback` 覆盖。
:::

## 都拿不到 8，两种原因

| Alice 选择 | 模型参数 | 停止位置 |
|---|---|---|
| 8 | 7 | `execute` 在编号检查处抛出 `ValueError`，未访问数据库 |
| 8 | 8 | `lookup` 只能按 Alice 身份查，8 属于 Bob，抛出 `LookupError` |

第一行的问题在请求范围，第二行的问题在可见性。两种情况都没有文档可回填，也没有发出第二轮请求。

**结构化输出与工具调用** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [函数调用](https://developers.openai.com/api/docs/guides/function-calling) · [推理与用量](https://developers.openai.com/api/docs/guides/reasoning) · [会话状态](https://developers.openai.com/api/docs/guides/conversation-state)
