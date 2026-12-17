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

## 自己动手

在 PyCharm 中运行 `labs/l15_sse.py`。加一条只发第一段就直接 return 的分支。让客户端分别识别成功、明确失败和无终态关闭。

::: details 展开参考解法与验收结果
读取事件列表，末项是 done 才成功，末项是 failed 显示失败，其余情况标中断。新增分支应得到 200 与单个 chunk，既不能落完整回答，也不应再自动发送第二次请求。
:::

**流式输出与异步处理** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [FastAPI SSE](https://fastapi.tiangolo.com/tutorial/server-sent-events/) · [流式事件](https://developers.openai.com/api/docs/guides/streaming-responses)
