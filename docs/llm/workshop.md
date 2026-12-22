# 实战 · 带只读工具的文档问答服务

这次把第三篇的文档柜扩展成问答服务。用户选中一篇文档，输入问题。后端验证身份，让模型提出一次只读查询，检查编号，读出可见原文，再把结果交回模型。最终提供普通 JSON 和 SSE 两种输出。

## 先在纸上验收

Alice 创建《接口规范》，正文只有一行“接口查询支持分页。”。她问“查询支持分页吗？”接着问“再确认一下？”。Bob 用相同编号来问第一句。先预测四条结果。

| 动作 | 应观察到的行为 |
|---|---|
| Alice 普通问答 | 回答“接口查询支持分页。”，带来源编号 |
| Alice 流式问答 | 两段文字和一个完成事件 |
| Alice 追问，带上第一问 | 仍能从话题和原文得到回答 |
| Bob 普通问答 | 404，文档正文不会被回填给模型 |

**运行范围**　配套服务将真实的 FastAPI、SQLite、Pydantic 和 Python SDK 接在一起。SDK 的网络出口由本地替身接管。替身只会识别“分页”与指定原句，其余情况返回“资料不足。”。用量也由测试数据提供。这项实验检验的是调用流程和权限。若要验证自然语言理解，请另做[真实模型实验](./first)。

## 主线作业 · 从空路由接通两次模型调用

先把两个接口写出来。后面的许可回收实验和多协议迁移各自独立，可以第二次阅读时再做。在 PyCharm 里另开一份[配套工程](/workshop.zip)作为练习副本。保留第三篇 `shelf` 文档服务、`qa/offline.py` 离线传输和 `qa/protocol.py` 契约。只在副本中重写 `qa/answer.py` 和 `qa/service.py`，这样原来的验收程序无需改导入路径。选择 Python 3.12 项目解释器，右键运行测试函数，不直接运行包里的模块。

**第一步，写一个能产出事件的问答函数。** 在 `qa/answer.py` 写下导入与签名。先把下面的占位异常留着，让你能区分“模块可以导入”和“调用已经完成”。

```python
from time import perf_counter

from .protocol import READ, RULE, feedback, refused, select_call


async def answer(client, model, question, lookup):
    raise NotImplementedError("接通首轮、读取与次轮")
    yield "chunk", {"text": ""}
```

替换函数体，从[回填实验](./loop)接入前两轮请求。`select_call` 通过后才执行 `await lookup(question.doc_id)`，正文超过 2000 字符按本课限制失败。第二轮用 `async with stream` 消费响应。收到非空文字增量就产出 `("chunk", {"text": ...})`。只有 `response.completed`、状态完成、没有拒答且最终正文与已发片段拼接一致时，才产出一次 `done` 并返回。拒答、中止、流提前结束都抛出 `ValueError`。给成功结果带上 `doc_id`、两轮总用量和首段、总时长。

**第二步，在文档柜上挂空路由。** 在 `qa/service.py` 先写下面的起始代码。客户端跟随应用生命周期，每次查库独立创建和关闭会话。`User` 从文档柜现有依赖注入取得，禁止把它变成模型参数。

<<< @/../examples/qa/service.py#starter [qa/service.py · 起点]

在 `build` 内部依次补上 `events`、`ask` 和 `stream`。最后仍在 `build` 内，缩进四个空格，写 `app.include_router(router)` 和 `return app`。不要在注册装饰器之前就把空路由挂载到应用上。可以先只写空路由和最后两行，运行第一个测试，观察未接通时的失败。

| 要写的函数 | 输入与职责 | 容易漏掉的退出路径 |
|---|---|---|
| `events(q, request, user)` | 从 `request.app.state` 取引擎与模型，在线程池调用 `read_body`，消费 `answer` | 权限异常保留 404，模型协议错误转 `failed` 502，超时 504 |
| `ask` | POST `/ask`，积累片段，收到 done 才返回全文和元数据 | 收到 failed 转为对应 HTTP 错误，无完成事件不交半份答案 |
| `stream` | POST `/ask/stream`，将同一事件转换为 `ServerSentEvent` | 已开流后以 failed 结束，不补 done |

**第三步，先验收失败，再补重试和指标。** 两条路由共用 `events`，相当于 Java 的两个 Controller 方法复用同一个 Service。只在这个共享层加[并发与清理](./concurrency)、[限流重试](./retry)和[整次请求计时](./metrics)。不要给两个入口各写一次工具调用。两层异步生成器都要在消费方使用 `aclosing`。

::: details 对照实现 · 共享事件层与两条路由
这两段都在 `build` 内。网页可能去掉公共缩进，粘贴后检查 `async def events` 与 `router = ...` 对齐。`answer` 的完整实现放在下面“沿着一次请求读源码”处。

<<< @/../examples/qa/service.py#events [qa/service.py · events]

<<< @/../examples/qa/service.py#routes [qa/service.py · routes]

```python
    app.include_router(router)
    return app
```
:::

## 用四个测试检查自己写的服务

在 `tests/test_qa.py` 逐项运行。每次由临时数据库创建文档，使用创建响应中的编号。先猜模型会收到几次请求、正文会被读取几次，再看断点。

| PyCharm 测试 | 要观察到什么 | 失败优先查哪里 |
|---|---|---|
| `test_question_and_history` | 普通回答带实际来源编号，流式两段文字、一次完成 | 回填的编号和文档原句 |
| `test_invalid_tool` 中编号为字符串的用例 | 普通接口 502，首轮之后零读取 | `ReadArgs` 和 `select_call` 是否先于查库 |
| `test_owner_and_conversation` | Bob 得到 404 或 failed，出站请求里无 `NOTE77` | 用户来源和读取条件 |
| `test_partial_is_not_success` 的 eof 用例 | 一段后 failed，没有 done，普通接口 502，下一次请求成功 | 是否误把流结束当成完成，许可是否释放 |

再运行 `try_qa_trace.py`，保留[同一问题的一次成功和一次中断](./metrics)。暂时没有电脑时，按上表逐步写出请求顺序，尤其注意流开始后 HTTP 状态可能仍然为 200。

## 整体验收 · 一次跑通普通问答和流式问答

在 PyCharm 打开解压后的工程根目录，选择安装好依赖的 Python 3.12 解释器。右键 `verify_llm.py` 运行。它通过 TestClient 调用同一套接口，创建临时库，结束后自动清理，无需提前启动服务器。

<<< @/../examples/verify_llm.py [verify_llm.py]

```text
离线 接口查询支持分页。 218
['event: chunk', 'event: chunk', 'event: done']
追问 接口查询支持分页。
换人 404
```

上面是标准输出。另有一行带随机请求编号和 `failed=404` 的日志，来自有意进行的跨用户测试。示例的 218 来自首轮 80+10、第二轮 120+8，不对应真实账单。

## 在浏览器里完成同一条链路

1. 如果第三篇的 `main.py` 正在运行，点 Stop 释放 8000 端口。右键 `main_llm.py` → **Run**。打开本机 [接口文档](http://127.0.0.1:8000/docs)，确认有 `POST /ask` 和 `POST /ask/stream`。这两个接口只在新入口注册。
2. 点击 **Authorize**，在 Bearer 输入框填 `demo-a`，授权后关闭弹窗。展开 `POST /documents`，点 **Try it out**，提交下方第一段 JSON。记下响应里的 `id`。
3. 在 `POST /ask` 提交第二段 JSON，用实际编号替换 1。再到 `POST /ask/stream` 提交相同内容。若界面一次性显示所有事件，按[流式接口实验](./sse)用逐行客户端观察。
4. 在普通接口提交第三段 JSON。删除 `previous` 之后重试，观察资料不足的分支。最后在授权窗口退出，再填 `demo-b`，重试第一问。
5. 实验结束点 Stop。此入口沿用第三篇的本地数据库，手工创建的数据会保留。只使用自己编造的文本。用 Alice 身份可以删除刚刚创建的测试文档。

```json [创建文档]
{"title": "接口规范", "body": "接口查询支持分页。"}
```

```json [第一次提问]
{"doc_id": 1, "question": "查询支持分页吗？"}
```

```json [带上一次问题]
{"doc_id": 1, "previous": ["查询支持分页吗？"], "question": "再确认一下？"}
```

普通接口的 JSON 中，`answer` 是全文，`mock=true` 表示模拟，`doc_id` 标识本次读取来源，`tokens` 汇总成功尝试的两轮用量。`first_ms` 和 `total_ms` 记录本次尝试，`request_first_ms` 和 `request_ms` 包含排队及重试，`request_tokens` 在失败尝试用量未知时为空。`previous` 最多携带三条历史问题，服务端不自动保存整个对话。每次都要用当前身份重查原文。

## 沿着一次请求读源码

| 在 PyCharm 打开的文件 | 最值得停下来的地方 |
|---|---|
| `qa/service.py` | `events` 中查看请求编号、许可和总时限。`read_body` 按用户和编号读取，结束后关闭会话 |
| `qa/protocol.py` | `select_call` 要求恰好一次允许的动作，严格校验 JSON 和用户选定的编号 |
| `qa/answer.py` | 观察 `items` 从一个用户输入扩展到包含函数请求和函数结果，再处理第二轮事件 |
| `qa/offline.py` | `simulate` 解析 SDK 发出的请求，生成首轮函数请求或第二轮合成的 SSE |
| `tests/test_qa.py` | 选取一个错误分支，单独运行该测试，观察 HTTP 和 SSE 的区别 |

下面展开的是**完整的两轮调用代码**。可以先只看两个 `responses.create` 之间的五行。实际例子中 `lookup` 由服务注入，模型不能指定用户。为保持实验范围可控，超过 2000 个字符的文档会在回填前中止，这个保护值与模型的 Token 上限是两回事。

::: details 查看 qa/answer.py 的完整实现
<<< @/../examples/qa/answer.py [qa/answer.py]
:::

使用 `Debug` 在 `select_call` 和 `feedback` 处各放一个断点。Alice 会先后停两次，Bob 只能到前一个断点。调试时暂停超过请求总时限可能触发超时，单步练习可以先在测试里为 `build` 传更长的 timeout。

## 如何将同一个接口换成真实模型

先运行根目录的 `try_model.py`，默认看到“离线模拟”和 `mock=True`。再对照[首次调用的环境配置](./first)，只在这一个脚本的运行配置中开启真实请求。它通过 `build(path, remote_client, timeout=60, model=model)` 注入异步客户端，用 TestClient 向临时数据库写入一篇合成文档，再调用 `POST /ask`。成功时 `mock=False`，结果和费用取决于所选模型。服务不会自动重试真实请求。

保持工具、文档和问题不变，先对比返回状态、引用编号与生成文字，再看模型请求的用量。真实调用也要分别检查首轮工具选择与第二轮文本。返回 502 时可以在 `qa/service.py` 捕获异常的分支放断点，检查异常类型和上游状态。不要把请求头、文档原文或密钥写入日志。

## 运行一次失败演练

| 改变的一个条件 | 普通接口 | 流式接口 |
|---|---|---|
| 请求多传 `owner` | 422 | 进入流之前返回 422 |
| 用 Bob 读取 Alice 的编号 | 404 | 已开始的流发 `failed`，数据里是 404 |
| 模型返回别的文档编号 | 502 | `failed`，不会执行越界查询 |
| 模拟持续限流 | 有限重试后 429 | `failed`，不发 done |
| 两段间断开 | 502，不返回成功全文 | 已有文字保留为临时结果，终止为 failed |

在 PyCharm 打开 `tests/test_qa.py`，运行 `test_partial_is_not_success`，再运行整套 pytest。测试使用临时数据。若界面显示成功，先检查是否仅凭 HTTP 200 就把任务标记完成。

## 哪些设计值得重新考虑

这个问题已经给出了编号，直接按权限读文档再生成，通常能省去第一轮模型请求。教材刻意保留它来演示工具协议。面试时可以拿两种实现跑同一批题，对比请求数、首段耗时和失败点。已知编号也不能证明这篇资料足以回答问题。等到文档越来越多，下一步就要比较怎样找到正确片段、过滤过期版本并验证引用。

目前后端返回的是读取过的文档编号，没有逐条验证模型陈述。离线替身能识别固定句子，不能推断“最多几条”这类问题。把 [结构校验](./validation) 和 [效果评测](./evaluation) 接进实际业务，才能判断模型改动是否值得保留。

::: details 自测 · Bob 没看到原文，是否就证明他的请求没有把 Alice 的原文发给模型？
单看返回结果无法判断。检查出站请求顺序和 test_owner_and_conversation 的断言，第一轮只含用户提供的问题和编号，查库被拒绝后没有回填 Alice 的文档正文。
:::

::: details 面试追问 · 如果把查询能力移到已有 Java 服务，哪些条件必须保持？
Java 端从可信身份上下文重新鉴权，约定查不到、无权限、超时的错误语义。Python 端传递请求编号和剩余时限，限制重试次数。用同一组测试验证切换前后可见范围和故障处理一致。
:::

## 选修一 · 复现一次提前返回引起的资源延迟释放

`events` 在持有超时上下文和信号量时逐段产出数据。最后一次 `yield "done"` 仍处在受保护的代码块里。普通 HTTP 路由一拿到 done 就返回，异步循环不会主动再拉取下一项。若依靠垃圾回收，关闭动作可能落到另一个任务，调用方已经无法确定许可证何时归还。

```python [qa/service.py · /ask 核心消费逻辑]
from contextlib import aclosing

async def collect(source):
    parts = []
    async with aclosing(source) as events:
        async for kind, data in events:
            if kind == "chunk":
                parts.append(data["text"])
            elif kind == "done":
                return "".join(parts)
            elif kind == "failed":
                raise RuntimeError(data["code"])
    raise RuntimeError("缺少完成事件")
```

上面省略了 HTTP 映射。配套工程在路由中包住外层生成器，`events` 又包住 `answer`，最后由上游流的上下文管理器关闭连接。任一层提前返回都应找到对应的退出路径。若上游只给出部分文字，普通接口返回 502，流式接口不能宣告完成。

| PyCharm 里右键运行的测试 | 观察点 |
|---|---|
| `test_return_releases_slot_in_request_task` | 并发限额改为 1。读取和 finally 在同一任务运行，返回后仍能再获取许可 |
| `test_missing_done_fails_closed` | 只产出一段文字，返回 502 且归还许可 |
| `test_partial_is_not_success` | 在更靠近网络的位置中断，检查流式失败与普通接口错误 |

第一个用例在修复前复现过执行任务不一致。即使某次观察到信号量已经可用，仍应比较起始和结束的任务身份，避免测试因为后台清理碰巧及时而通过。可对照 [Python 3.12 的 aclosing](https://docs.python.org/3.12/library/contextlib.html#contextlib.aclosing)。

**换供应商时的分界。** [多模型实验](./adapters)演示协议和消息归一化。这个 HTTP 服务仍使用 Responses 的完整两轮工具流程。要替换整个服务，还得逐端实现工具回填、流式终态、用量与清理，再重跑这里的权限和中断用例。

## 选修二 · 让三个适配器回答同一道文档题

在 PyCharm 运行 `try_qa_providers.py`。它是可单独运行的两轮协议回放，固定走内存 HTTP。Alice 能读文档 7，Bob 只能读 8。双方都问“查文档 7，原样引用是否支持分页的句子”。先猜哪一步分叉，再展开实现。

<<< @/../examples/try_qa_providers.py#qa [try_qa_providers.py · 身份来自调用方]

```text [三种协议的本地回放]
responses 接口查询支持分页。 不可见
chat 接口查询支持分页。 不可见
anthropic 接口查询支持分页。 不可见
```

::: details 对照实现 · 三种协议分别把调用编号放在哪
<<< @/../examples/try_qa_providers.py#next [try_qa_providers.py · 第二次请求]

Responses 继承原来的输出项。Chat 按函数调用编号接一条 tool 消息。Messages 在下一条用户消息里提交 tool_result。这里只保留合成题中用到的字段。上线前还要适配各协议对推理内容、签名、工具声明和消息顺序的约束。
:::

运行 `tests/test_qa_providers.py`。每种协议中，Bob 只触发一次出站请求，Alice 有两次，只有她的第二次请求含正文。如果模型第二轮继续要求读工具，实验会终止，避免再次查库。这个实验只验证协议转换和授权顺序，未评价真实模型。

## 自己动手

在 PyCharm 中运行 `verify_llm.py`。不要先看答案。在临时库中再创建一篇“导出规范”，正文为“导出格式为 CSV。”。改写离线替身，增加导出格式问题的支持。要求旧分页题继续通过，Bob 仍不能读取，且没有规则时仍返回资料不足。

::: details 展开参考解法与验收结果
在 `qa/offline.py` 的分页分支与兜底分支之间追加如下分支。

```python
elif "导出格式" in topic and "导出格式为 CSV。" in body.splitlines():
    parts = ["导出格式", "为 CSV。"]
```

向新文档提问“导出格式是什么？”，应返回“导出格式为 CSV。”。换到分页文档问同一句应得到资料不足。用 demo-b 查询新文档应为 404。再运行原有测试，确认旧题没有退化。这只扩展了本地替身覆盖的输入，没有训练模型。
:::

**综合实战** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [OpenAI 快速入门](https://developers.openai.com/api/docs/quickstart) · [函数调用](https://developers.openai.com/api/docs/guides/function-calling) · [流式事件](https://developers.openai.com/api/docs/guides/streaming-responses) · [评测实践](https://developers.openai.com/api/docs/guides/evaluation-best-practices)
