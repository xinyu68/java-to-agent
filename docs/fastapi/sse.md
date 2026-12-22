# SSE 流式响应

想让读者先看到知识库的第一条结果，后面的检索或模型生成可以边完成边发送。Server-Sent Events 使用一个长 HTTP 响应，由服务端向客户端发送多条有边界的事件。

## 从 yield 到网络事件

本书示例使用的 FastAPI 0.139.2 带 `fastapi.sse` 模块。一次 `GET /events` 会得到连续四条事件。若旧环境找不到该模块，检查[实际依赖版本](../engineering/dependencies)。

<<< @/../examples/web/f17_sse.py [web/f17_sse.py]

普通 `return` 一次结束函数。异步生成器的 `yield` 每次交出一个事件。`event` 供客户端区分消息种类，`id` 标识事件位置，`data` 会按 JSON 编码，空行分隔两条事件。这里最后一个 `done` 由我们自己的协议定义。

```text
event: chunk
data: {"text": "\u627e\u5230"}
id: 1

```

控制台里的 `\u627e\u5230` 是 JSON 对“找到”的 Unicode 转义。对 `data:` 后面的内容调用 `json.loads` 就能还原中文。字段顺序可以不同。客户端应按字段名和空行处理，直接按网络分块边界拆字符串可能截断一条事件。

## 客户端怎样拼出一句话

把每条消息的 `data` 解码后，客户端按事件类型决定追加文本还是核对总数。

| 收到的事件 | 解码后的数据 | 此时屏幕上显示 |
|---|---|---|
| chunk，编号 1 | `{"text":"找到"}` | 找到 |
| chunk，编号 2 | `{"text":"两篇"}` | 找到两篇 |
| chunk，编号 3 | `{"text":"文档"}` | 找到两篇文档 |
| done | `{"total":3}` | 找到两篇文档，标记完成 |

`total` 统计三条内容事件，和字符数、网络包数都没有固定关系。

浏览器原生 EventSource 使用 GET，且不方便设置自定义 Authorization 头。需要正文或认证头时，可以改用支持流式响应的 HTTP 客户端。

## 已显示完整句子，为什么还在等

先设一个断点。客户端刚显示“找到两篇文档”，服务器还没发 `done` 就断开。可能还有一段“，其中一篇已过期”。仅凭中文句子看起来完整，客户端无法作出判断。

这条接口约定同一份结果从 1 连续编号，内容不可变。`done.total` 是**整份结果的片段数**。在 PyCharm 新建 `f17_reader.py`，分两步写接收器。先把行还原为事件，再把事件合并到同一个回答。两步分开，调试时能看出错在拆包还是在业务判断。

### 第一步　空行才交付事件

`response.iter_lines()` 给的是去掉行结束符的字符串迭代器。把 `["id: 1", "event: chunk", 'data: {"text":"找到"}', ""]` 交给下面的函数。先遮住最后一项，推测能取到几条事件。

```python
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
```

<<< @/../examples/web/f17_reader.py#frames [f17_reader.py · 追加在导入之后]

`partition(":")` 只切第一个冒号，JSON 里的冒号会留下。`data` 有多行时按换行拼接。注释心跳没有数据，会被略过。最后一项空字符串到达前一条也取不到。即使 JSON 刚好能解析，也可能还有下一行 `data`。连接结束时丢掉没有空行的尾帧，重新连接要用新的解析器。

这是[事件流规范](https://html.spec.whatwg.org/multipage/server-sent-events.html#event-stream-interpretation)中的一部分。这里约定每个 `chunk` 显式给出编号，数据为 JSON 对象，客户端自己保存已接收的位置。浏览器自动重连与 `retry` 字段不在这个函数的职责内。

### 第二步　把进度留在连接外

在同一文件继续写 `Answer`。每次 `receive` 都创建一个新帧解析器，已经确认的 `parts` 则跟着本次回答跨连接保存。切换任务要新建 `Answer`，两个回答都可能有编号 1。

<<< @/../examples/web/f17_reader.py#answer [f17_reader.py · 继续追加]

假设已有两段，列表长度为 2。编号 3 的下标为 2，正好可以追加。编号 2 落在已有位置，只有文字相同才允许跳过。编号 4 表示漏了一段，先停下来查游标。直接把游标改成 4 会把缺失的第 3 段永久跳过。

### 先模拟断流，再接 HTTP

第一次只读到 1、2，假设保存到外部的游标还停在 1。第二次服务器从 2 开始重发。在下面两次 `receive` 处打断点，分别记录 `parts` 和 `complete`。

<<< @/../examples/web/f17_reader.py#replay [f17_reader.py · 运行入口]

```text
2 找到两篇 False
3 找到两篇文档 True
```

现在把第二次输入中的 `end` 改成 `end.rstrip("\n") + "\n"`。先预测屏幕上的文字和完成标记，再运行。文件末尾的成功断言应当失败。

::: details 为什么最后一行有换行，仍然没有结束
一个换行只结束 `data` 这一行。再有一个换行才产生空行。三段文字都显示了，但没有交付 `done`，所以 `complete` 仍为 `False`。恢复原样，再把 `total` 改成 2，应得到“结束计数不符”。这次是收到了不可信的结束事件。
:::

## 如何确认真的是逐段返回

TestClient 适合断言事件内容和结束标记，可能缓冲到流结束。要观察时间，在 PyCharm 新文件中复制本页从 `import asyncio` 到最后一个 `yield` 的服务代码，把间隔临时改成一秒。用下面这段替换原有的 `if __name__` 入口，右键运行作为服务端。

```python
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
```

再在 `f17_reader.py` 同目录建一个文件运行客户端。`iter_lines()` 每交出一行就打印，随后交给接收器。前三段约每秒出现一段，统计紧跟第三段。若事件同时出现，再检查代理缓冲和上游是否先拼接了完整结果。

```python
import httpx
from f17_reader import Answer

def observe(lines):
    for line in lines:
        if line.startswith("data:"):
            print(line, flush=True)
        yield line

answer = Answer()
for attempt in range(2):
    headers = {"Last-Event-ID": str(len(answer.parts))}
    try:
        with httpx.stream("GET", "http://127.0.0.1:8000/events", headers=headers) as r:
            r.raise_for_status()
            answer.receive(observe(r.iter_lines()))
    except httpx.TransportError as exc:
        print("连接中断", type(exc).__name__)
    if answer.complete:
        break
print("".join(answer.parts), answer.complete)
```

本例只为同一份固定结果多试一次。HTTP 出错或事件内容矛盾时让异常暴露出来。两次连接都提前结束就保留未完成标记。要在不占端口的情况下核对真实路由返回的帧，右键 `web/test_delivery.py` 运行 pytest，查看 `test_resume` 与 `test_last_blank_line`。它们主动截断收到的行，网络断开的清理另见下文。

::: details 自测 · 已显示“找到两篇文档”，连接却在 done 之前断开，能标成完成吗？
按本例的协议还不能。客户端要保留已显示的文本并提示中断，只有读到结束事件且计数一致才标记完成。即便有事件编号，重连后能否补发还取决于服务端是否保存了事件。
:::

## 断线后从第几条接着读

运行 `web/f17_resume.py`。这是第二个独立应用。它把三条内容固定成“你”“好”“！”，用普通 `StreamingResponse` 手写帧，方便观察协议。这里的 `data` 为单行纯文本，也没有 `done`，不要直接传给上面的 JSON 接收器。真实模型文本可能含换行，建议继续使用本章前面的 SSE 编码器。

<<< @/../examples/web/f17_resume.py#replay [web/f17_resume.py]

若客户端已经处理完第 2 条，重连时带 `Last-Event-ID: 2`，得到以下内容。每个空行结束一帧。第一行是注释心跳，既不产生业务消息，也不推进编号。

```text
: ping

id: 3
data: ！

```

本例只演示一次心跳。长时间没有内容时要周期性发送，间隔小于沿途最短空闲超时。FastAPI 自带的 SSE 响应支持自动保活。重连时要依据当前用户、任务和事件序号查可重放的记录。日志已经过期时可约定返回 410 并让客户端重新获取快照。客户端按任务和编号去重，收到终止事件后主动关闭 EventSource。

## 把客户端离开变成可复现的测试

仅靠 TestClient 读完短响应，看不出中途离开会怎样。下面直接驱动 ASGI 2.3 这条断连分支，等首条数据发出，才投递 `http.disconnect`。生成器正在等待下一条，取消时进入 `finally`。

<<< @/../examples/web/f17_resume.py#cancel [web/f17_resume.py]

::: details 输出 first closed 能证明哪件事？删掉断连消息会怎样？
证明本次模拟下生成器的清理逻辑执行了。若 `receive` 一直等着，外层两秒保护超时会让测试失败。较新 ASGI 规格还可能由发送时的异常暴露断连，仍需在真实服务器与代理后验证。

真实代码在 `finally` 里关闭上游流、释放并发名额，捕获取消后继续向外传播。若模型任务由另一个工作进程独立运行，仅关闭本连接不会自动停掉推理，需明确发送取消信号或允许任务继续并保留回放。数据库连接何时归还可回看 [作用域实验](./depends)。
:::

## 自己动手

在 PyCharm 先运行 `f17_sse.py` 核对事件内容，再按上面的双文件实验看抵达时间。实验后用 Stop 关闭占用 8000 端口的进程。

加入一段“。”，让 done 的 total 随列表变化。客户端还应检查什么？

::: details 展开参考解法与验收结果
把文件顶部的 `words` 改为 `["找到", "两篇", "文档", "。"]` 后重新启动。校验上限和结束计数都来自 `len(words)`。再将测试中的成功结果改为 4 段，越界游标改为 5。用游标 3 应只收到句号和 `done`，用 4 应只收到 `done`。
:::

延伸阅读 · [FastAPI SSE](https://fastapi.tiangolo.com/tutorial/server-sent-events/)
