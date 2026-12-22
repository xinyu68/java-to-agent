# 用 FastAPI 转发模型流

上一章读的是模型服务发出的事件。网页只需要知道追加了哪些文字、回答是否完整、失败时该怎么办。后端可以定义更小的协议，把供应商的事件差异留在服务端。

## 设计浏览器能理解的三种事件

复习 [FastAPI 的 SSE 基础](../fastapi/sse)。本例使用 `POST` 提交问题，在同一条 HTTP 响应里分段发送结果。

| 事件 | data 示例 | 前端处理 |
|---|---|---|
| `chunk` | `{"text":"支持"}` | 追加临时文字 |
| `done` | `{"total":2}` | 核对完整性后确认成功 |
| `failed` | `{"code":502}` | 将已有回答标成未完成 |

这里的 `total` 只是本章的片段数。综合项目会在 done 返回来源、用量和耗时。HTTP 头一旦发出，就不能把已经开始的 200 响应换成 502。

## 直接跑一次正常路径和断流路径

<<< @/../examples/labs/l15_sse.py [labs/l15_sse.py]

```text
200 ['event: chunk', 'event: chunk', 'event: done']
200 ['event: chunk', 'event: failed']
```

`yield` 把控制权交回框架。发生异常时要在失败事件后退出，尤其不要在 `finally` 中无条件发 done。若是浏览器先断网，连失败事件也可能发不到。客户端应把没有终态的连接关闭识别为中断。

## 在真实连接中排查“最后一次性显示”

TestClient 的汇总文本能证明顺序，不能证明到达间隔。启动综合服务，按最后一章创建文档，再在另一个 PyCharm 文件中运行这段本机客户端。将 1 换成实际编号。

```python
import httpx

with httpx.stream(
    "POST", "http://127.0.0.1:8000/ask/stream",
    headers={"Authorization": "Bearer demo-a"},
    json={"doc_id": 1, "question": "支持分页吗？"},
    timeout=20,
) as response:
    response.raise_for_status()
    for line in response.iter_lines():
        if line:
            print(line, flush=True)
```

先确认响应类型含 `text/event-stream`，再检查应用是否攒齐全文才返回、反向代理是否缓冲、客户端是否逐行消费。浏览器原生 EventSource 适合 GET 订阅。本例需要 POST 请求体和鉴权头，可以用 fetch 读取流并配合 SSE 解析器。离线替身本来就会很快交付所有片段，测间隔应使用带延迟的测试源。

::: details 自测 · 为什么失败实验里仍看到 HTTP 200？
响应已经开始。中途的业务失败由 SSE 事件表达。若鉴权在进入生成器前就失败，仍可以直接返回 401。
:::

::: details 面试追问 · 用户关掉页面后，模型一定停止计费吗？
本地连接断开只说明这一段传输结束。还要观察取消信号是否传到上游，客户端是否释放流，以及服务商实际返回的用量。无法确认时记录未知。
:::

## 把一次断流拆成客户端、应用和上游三个观察点

浏览器用 POST 发送问题，原生 EventSource 构造器无法携带这份 POST 请求体。可以通过 fetch 读取响应体，并交给完整的 SSE 解析器。不要把每个网络块直接交给 JSON.parse。一个汉字可能跨两个块，一个块也可能有两条事件。

| 时刻 | HTTP 与事件 | 页面和后端各做什么 |
|---|---|---|
| 请求参数不合格 | 尚未开流，422 | 页面显示参数错误，服务不创建模型请求 |
| 第一段文字已发 | 200，chunk | 暂存片段，标记尚未完成 |
| 上游中途超时 | 已发响应头，failed | 页面保留错误提示，服务关闭流，释放许可 |
| 用户主动停止 | 连接取消，未必能送出 failed | 服务清理资源，页面本地标记取消 |

在两个位置记录相同请求编号、单调时钟值和事件种类。若上游每 200 毫秒有增量，应用也逐段发送，客户端却最后一次收到，比较直连与经过代理的结果，再检查代理缓冲和客户端读取方式。上游已经一次性返回时，改代理配置也不会产生新的增量。

## 客户端何时可以把文本写进历史

先别做页面。在 PyCharm 新建 `reader.py`，把 `iter_lines()` 想成逐行到达的输入。服务端一帧可能分多行到达，也可能与下一帧共用一个网络包。这里已经由 HTTP 客户端完成字节解码与分行，空行才表示本帧可以交付。

| 从发出请求起 | 收到的行 | 本次能否更新历史 |
|---|---|---|
| 10 ms | `: ping` 和空行 | 注释心跳，忽略 |
| 35 ms | `event: chunk` 与 `data: {"text":"支持"}` | 仍在组帧 |
| 40 ms | 空行 | 首段可显示，暂存“支持” |
| 50 ms | `failed` 的完整帧 | 显示失败，丢弃待保存内容 |

把消费逻辑分成两个函数。`frames` 集齐事件名与数据，`consume` 只关心是否收到有效文字和最终状态。先手写最后一个函数，分别让流在第一段之后失败、直接断开、成功结束。不要在收到 `chunk` 时立即写历史。

::: details 参考实现 · 对照三条时间线
<<< @/../examples/labs/l15_reader.py [reader.py]

```text
('失败', 40) []
('中断', 40) []
('已保存', 40) ['支持']
```

把 `success` 的最后一个空行去掉，第三条也会成为中断。这个例子只处理本教程约定的 JSON 数据和三种业务事件，不支持 SSE 自动重连或完整字段集。真实 HTTPX 连接还要捕获读超时与传输异常，结束临时展示，保持历史不变。
:::

前面小服务的 `done.total=2` 表示两段。综合服务 `done` 携带来源、用量和耗时，**没有** `total`。所以读取器根据事件名提交，不能用 `total == 2` 判断。把上面本机客户端的 `for line ...` 循环换成下面三行，仍然放在 `with httpx.stream(...) as response:` 内。先在文件开头写 `from time import perf_counter`，在进入 `with` 前记 `started = perf_counter()`，并保留 `response.raise_for_status()`。

```python
history = []
lines = ((round((perf_counter() - started) * 1000), line) for line in response.iter_lines())
print(consume(lines, history), history)
```

这里只从应用帧计算首段，和浏览器真正绘制文字之间还有渲染时间。配套 [回放脚本](./metrics) 使用 `TestClient` 校验顺序，无法用它模拟真实网络首段耗时。

## 自己动手

在 PyCharm 中运行 `labs/l15_sse.py`。加一条只发第一段就直接 return 的分支。让客户端分别识别成功、明确失败和无终态关闭。

::: details 展开参考解法与验收结果
读取事件列表，末项是 done 才成功，末项是 failed 显示失败，其余情况标中断。新增分支应得到 200 与单个 chunk，既不能落完整回答，也不应再自动发送第二次请求。
:::

**流式输出与异步处理** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [FastAPI SSE](https://fastapi.tiangolo.com/tutorial/server-sent-events/) · [流式事件](https://developers.openai.com/api/docs/guides/streaming-responses)
