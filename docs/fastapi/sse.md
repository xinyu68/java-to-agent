# SSE 流式响应

想让读者先看到知识库的第一条结果，后面的检索或模型生成可以边完成边发送。Server-Sent Events 使用一个长 HTTP 响应，由服务端向客户端发送多条有边界的事件。

## 从 yield 到网络事件

本书示例使用的 FastAPI 0.139.2 带 `fastapi.sse` 模块。一次 `GET /events` 会得到连续四条事件。若旧环境找不到该模块，检查[实际依赖版本](../engineering/dependencies)。

普通 `return` 一次结束函数。[异步生成器](../engineering/asyncio)则能在等待下一段的过程中多次 `yield`。`response_class=EventSourceResponse` 表示把每个 `ServerSentEvent` 按事件流的格式发送。`event` 是事件名，`id` 标识片段位置，`data` 携带数据。这里的 `chunk` 和 `done` 是双方约定的名字。最后一条通知客户端该核对总数了。

`last_event_id` 由 `Header` 从 `Last-Event-ID` 请求头读取。不传从 0 开始，传 2 就跳过编号 1、2。`AsyncIterator[ServerSentEvent]` 表示函数在异步迭代时会逐个交出事件。

<<< @/../examples/web/f17_sse.py [web/f17_sse.py]

第一条事件如下。末尾留着一个空行，它是接收方判断这条消息已经结束的依据。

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

假如客户端刚显示“找到两篇文档”，服务器还没发 `done` 就断开。可能还有一段“，其中一篇已过期”。仅凭中文句子看起来完整，客户端无法作出判断。

这条接口约定同一份结果从 1 连续编号，内容不可变。`done.total` 是**整份结果的片段数**。客户端有两种要分别保存的状态。一种是当前连接里还没凑成一条事件的行，另一种是这份回答里已经确认的文字。连接断了，前一种可以丢弃，后一种还要留给重连使用。

### 第一步　空行才交付事件

`response.iter_lines()` 交出不带行结束符的字符串。`data:` 行本身已经能解析成 JSON，也可能还有下一行数据。只有遇到空字符串，才能把这一组行当成一个事件交给上层。

```python
def collect(lines):
    data = []
    for line in lines:
        if not line:
            if data:
                yield "\n".join(data)
            data = []
        elif line.startswith("data:"):
            data.append(line.removeprefix("data:").removeprefix(" "))


wire = "data: 第一行\ndata: 第二行\n"
print(list(collect(wire.splitlines())))
print(list(collect((wire + "\n").splitlines())))
```

```text
[]
['第一行\n第二行']
```

一次换行只结束了第二个 `data` 字段，再加一个换行才有空行。这是只取数据的简化例子。下方完整版本还按第一个冒号切分字段，识别名字和编号，合并多行后才解码 JSON，并跳过没有数据的注释心跳。

### 第二步　把进度留在连接外

第一次只读到 1、2，假设保存在外部的游标还停在 1。第二次服务端从 2 开始重发。`Answer.parts` 保存已经展示的片段，`complete` 保存是否确认结束。`field(default_factory=list)` 为每个回答创建独立列表。

| 收到什么 | 检查 | 结果 |
| --- | --- | --- |
| 第一次的 1、2 | 编号连续 | 文字是“找到两篇”，未完成 |
| 第二次又收到 2 | 位置已存在，内容也相同 | 跳过，避免重复显示 |
| 接着收到 3 | 编号减一刚好等于已有数量 | 追加“文档” |
| 收到 `done`，总数为 3 | 数量与列表长度相等 | 标记完成，后续重复接收不再修改 |

断线时不能把残缺的最后几行接到新连接开头。新连接用新的行解析器，同一份回答则继续用旧的 `Answer`。切换到其他任务要换一份回答对象，因为不同任务都可能有编号 1。

::: details 只有标准库的完整接收器 · 两次连接和一次完成

`frames` 把一组行转换成事件、编号和 JSON 对象。`receive` 按上表更新答案。`isascii` 和 `isdecimal` 合起来只接受 ASCII 十进制数字，`type(total) is int` 也防止把布尔值当成计数。末尾已经给出两次输入。

<<< @/../examples/web/f17_reader.py [web/f17_reader.py]

```text
2 找到两篇 False
3 找到两篇文档 True
```
:::

编号从 2 直接跳到 4，说明漏了第 3 段。重发的 2 若变成另一段文字，也不能安全合并。两者都要停止并检查服务端记录。最后一条 `done` 如果只带一个换行，仍是未交付的事件。如果有完整空行却声称 `total=2`，则抛出“结束计数不符”。

## 如何确认真的是逐段返回

`TestClient` 适合核对事件内容，有时会把正文缓冲到最后才返回。即使最终得到三条内容，也无法据此推断第一条何时到达。下面的独立脚本在本机建立真实的 HTTP 连接，让发送与接收互相确认一次。

1. 服务端先交出一个 `chunk`，然后等待一个名为 `received` 的线程事件。
2. 客户端收到完整的空行后，先查看结束事件有没有生成，再通过 `received.set()` 发出信号。
3. 只有这时服务端才把 `sent` 标为真并产生 `done`。如果所有内容都等到最后才交付，就无法得到这一对结果。

```text
chunk 已生成结束事件 False
done 已生成结束事件 True
```

::: details 真实回环连接 · 单个文件启动服务和客户端

脚本使用 Uvicorn、HTTPX 和 FastAPI。`socket` 只绑定本机空闲端口。`threading.Event` 在同一进程的两个线程之间传递信号，`asyncio.to_thread` 避免服务端阻塞事件循环。客户端只观察事件名和空行，正文解码见上面的接收器。这里的线程信号用于观测，实际的 SSE 连接仍是服务器单向发送。`finally` 在结束时关闭服务。

<<< @/../examples/web/f17_live.py [web/f17_live.py]

```text
chunk 已生成结束事件 False
done 已生成结束事件 True
```
:::

实际经过代理还可能遇到缓冲。判断实时性要分别观察生成、服务端交出、客户端收到的时刻。重连时，`web/test_delivery.py` 中的 `test_resume` 和 `test_last_blank_line` 分别覆盖重放和缺少最后一个空行的情况。

## 断线后从第几条接着读

`web/f17_resume.py` 是第二个独立应用。下面的手写路由是其节选。它把三条内容固定成“你”“好”“！”，用普通 `StreamingResponse` 手写帧，方便观察协议。这里的 `data` 为单行纯文本，也没有 `done`，不要直接传给上面的 JSON 接收器。真实模型文本可能含换行，建议继续使用本章前面的 SSE 编码器。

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

## HTTP 都是 200，预览却只完成了一次

把前面[预览接口](./async)的正常返回改为两条事件。`count` 告诉页面找到了几篇，`done` 才代表这次传输完整结束。`mode` 是教学用的情景开关，`Literal` 限制它只能是列出的三个词。`marks` 是每次请求独享的记录列表。`asyncio.Event().wait()` 故意等一个不会主动到来的信号，以便模拟首段之后客户端离开。

<<< @/../examples/web/f11_boundary.py#endpoint [web/f11_boundary.py · 应用工厂]

```text
0 normal 422
2 slow 504 entered read timeout
2 pause 200 entered read count closed
2 normal 200 entered read count done closed
```

- 第一行没有 `entered`，请求被参数校验拦下。
- 第二行已经发起读取，首段还没送出，仍可用 504 表示失败。
- 第三行先收到 `count`，客户端断开使生成器进入 `finally`。清理完成却没有 `done`，页面不应显示“预览已完成”。
- 最后一行也有 `closed`，多出来的 `done` 才是关键差异。`closed` 在这个实验里只证明走到了清理位置。

::: details 可选 · 四次输入怎样交给 FastAPI
完整文件给应用传入 ASGI 2.3 格式的请求，记录 `http.response.start` 的状态码。只有停顿场景在收到第一段后发出 `http.disconnect`。这是确定性的应用层实验，没有远程服务或网络代理。`nonlocal` 用来更新外层函数的变量，`first` 是两个协程之间的通知信号。

<<< @/../examples/web/f11_boundary.py [web/f11_boundary.py · PyCharm 可直接运行]
:::

## 末尾多一个句号，游标怎么算

回到本页最初的 JSON 事件协议。假如结果由“找到”“两篇”“文档”“。”四段构成，`len(words)` 是 4，编号上限和 `done.total` 都是 4。

| Last-Event-ID | 返回事件 | 原因 |
| --- | --- | --- |
| 3 | 第 4 段句号，再发 `done` | 还有一段未确认 |
| 4 | 只发 `done` | 正文收齐，仍可以核对结束 |
| 5 | 422 | 超出这里的请求头范围 |

这种续读依赖服务端保存同一份结果。如果每次连接都让模型重新生成，重复的编号完全可能对应不同文字。下一章看[任务重试和业务回执](./tasks)怎样解决另一种重复。

延伸阅读 · [FastAPI SSE](https://fastapi.tiangolo.com/tutorial/server-sent-events/)
