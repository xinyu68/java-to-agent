# 跨语言流式输出

> 页面显示 RUNNING。网络断开后，Worker 又完成了两笔订单。用户重开页面，应该重发提交请求、重放每个事件，还是重新读取任务？

本章将 Python 的任务状态事件经 Java 转给客户端。用户看见的是**同一个任务的多次快照**。每一帧都有完整的当前状态，可以跳过早期画面。若内容换成模型逐字输出，每一段可能只含新增文本，丢一段就可能改变整个答案。这两种流需要不同的恢复策略。

## 先观察一次断线

先推进一帧，断开连接，再推进任务。注意页面停在哪一步、服务端又走到了哪里。最后点“重新查询”。

<HybridLab mode="stream" />

这个实验在浏览器里模拟进度，未连接个人电脑。只关闭事件连接不会向服务端发取消请求。业务上确实需要中止任务时，应单独调用 `POST /tasks/{uid}/cancel` 并核对结果。

## 读懂 SSE 的边界

```http
GET /tasks/0123456789abcdef0123456789abcdef/events HTTP/1.1
Host: 127.0.0.1:8021
X-Demo-Key: demo-a
Accept: text/event-stream
```

以下摘录只保留两个字段。一个事件以空行结束，`event` 定义事件类型，`data` 是本事件的负载。当前例子每个事件的 JSON 放在一条 `data` 行中。

```text
event: status
data: {"status":"RUNNING","attempt":1}

event: status
data: {"status":"WAITING_APPROVAL","attempt":1}

```

一段 TCP 数据可能只有 `event: sta`，也可能装着两个完整的事件。中文字符的 UTF-8 编码甚至可能跨越两个读取块。**读取块、文本行、SSE 事件是三个不同的边界。** Java 若只是转发，就直接拷贝字节。若要改写事件，必须先增量解码，再按空行组装事件，处理多行 `data`，并保留事件名等必要信息。

## Python 如何决定要不要发送

第一次读取先通过 FastAPI 依赖校验身份和任务可见性。这样无权访问的人会在发送第一帧前得到 404。之后只在任务状态、领取代次或已完成订单数变化时输出一份新快照。

```python [hybrid/api.py · 事件生成器节选]
row = first
last = None
for _ in range(40):
    marker = (row["status"], row["attempt"], len(row["results"]))
    if marker != last:
        yield ServerSentEvent(event="status", data=row)
        last = marker
    if row["status"] not in ("QUEUED", "RUNNING"):
        return
    await asyncio.sleep(0.1)
    row = await asyncio.to_thread(get, uid, user)
```

`yield` 把事件交回给响应层，`await asyncio.sleep` 让出当前执行机会，`to_thread` 让同步数据库查询离开事件循环。每条连接最多观察 40 轮，空闲时约 4 秒，实际还要加上读库与调度耗时。任务已进入待审批、审批中、成功、失败或取消状态时，发出当前快照就结束。

这个轮询方案没有事件历史表。同一个状态下的快速中间变化可能没有被采到。要逐条回放每次业务操作，需要额外持久化事件、生成单调序号，并支持按游标补读。

## Java 边读边写

查看 `PythonClient.relay`。检查 HTTP 状态码和媒体类型后，才进入这段代码。

```java [PythonClient.java · 转发循环]
out.setContentType("text/event-stream;charset=UTF-8");
ServletOutputStream sink = out.getOutputStream();
InputStream source = entity.getContent();
byte[] block = new byte[4096];
int count;
while ((count = source.read(block)) != -1) {
    sink.write(block, 0, count);
    sink.flush();
}
```

`read` 返回本次实际读到的字节数，最后一段通常填不满数组。写出整个 `block` 会混入上次遗留的字节。`flush` 尽早把当前内容交给下游，额外经过反向代理时还要检查代理缓冲。外层 `try` 负责关闭上游响应，在读取结束或向客户端写入失败时释放资源。

| 发生故障的位置 | Java 能做什么 | 客户端怎么恢复 |
|---|---|---|
| 收到第一帧之前，上游返回 404 | 保留 404 和 JSON 错误 | 核对任务编号与当前用户 |
| 第一帧之前，建立连接失败 | 返回 502 | 查询网关和 API 状态 |
| 已写出 200 和若干事件 | 不能撤回已提交的状态码 | 用任务编号查询快照 |
| 客户端主动关闭 | 下一次写入可能才发现断开 | 关闭订阅，任务独立执行 |

这里用 Spring MVC 同步转发，**每个活跃流都会占用一个 Servlet 线程**。示例把长连接放进独立的 4 条连接池，普通请求池仍然有 8 条。它隔离了上游 HTTP 连接，没有隔离 Servlet 线程或数据库。读上游的空闲超时配置为 20 秒，也管不到下游迟迟读不完的情况。长时间高并发订阅应评估异步 I/O、每用户订阅上限、慢消费者处理和断开传播，不能只调大池子。

::: details 展开 FastAPI 完整路由和 Java 转发实现
<<< @/../examples/hybrid/api.py [hybrid/api.py]

<<< @/../examples/hybrid/business/src/main/java/lab/business/PythonClient.java [PythonClient.java]
:::

## 在 PyCharm 实际订阅一次

保持 [Java 和 FastAPI 两个进程](./java-client)运行。下面的脚本会创建自己的任务，首次读到一个完整快照后主动关闭连接，再做一次普通 GET。只处理本教材的单行 JSON 格式，不作为通用 SSE 解析器使用。

```python [watch_task.py]
import json
from uuid import uuid4

import httpx

with httpx.Client(base_url="http://127.0.0.1:8021", timeout=8,
                  headers={"X-Demo-Key": "demo-a"}, trust_env=False) as client:
    created = client.post("/tasks", headers={"Idempotency-Key": uuid4().hex},
                          json={"orders": ["A17", "T30"], "minute": 20})
    created.raise_for_status()
    path = "/tasks/" + created.json()["task_id"]
    with client.stream("GET", path + "/events") as stream:
        stream.raise_for_status()
        for line in stream.iter_lines():
            if line.startswith("data:"):
                frame = json.loads(line[5:])
                print("事件", frame["status"], len(frame["results"]))
                break
    latest = client.get(path)
    latest.raise_for_status()
    print("查询", latest.json()["status"], len(latest.json()["results"]))
```

可能看到下面的输出，同一台电脑连续运行两次也可能不同。

```text
事件 QUEUED 0
查询 RUNNING 0
```

如果第一次订阅时任务已完成调查，两行都可能是 `WAITING_APPROVAL 2`。能否恢复正确的任务，比是否观察到每个中间状态更重要。

在 Windows 上提前关闭流时，Python 控制台偶尔可能记录 `ConnectionResetError: [WinError 10054]`。先核对报错时间是否刚好对应主动断开，再用相同的任务编号查询。若 GET 能返回，任务也继续推进，说明这次断线没有终止调查。若完整读完事件也反复报错或查询失败，继续检查 Java 转发日志和 API 进程，不能直接忽略异常。

::: details 自测 · 浏览器用 new EventSource(url) 能直接运行本练习吗？
本例要求身份头。原生 EventSource 构造器没有设置任意请求头的参数，`withCredentials` 也不能添加 `X-Demo-Key`。可选择支持请求头的流式客户端，或为真实同源 Web 应用设计会话认证。不要把长期凭据放进 URL。原生 EventSource 还有自动重连行为，业务已结束时应主动关闭。
:::

::: details 面试追问 · 用户断开后是否应该停止模型生成？
先判断任务的归属。只为当前连接生成的临时文字，可以转发取消信号并释放模型资源。已受理的持久调查任务可能还需要交付结果，断开订阅不代表撤销委托。用户单独取消时，还应判断是否已进入不可撤销的写操作阶段。
:::

## 自己动手

在 IDEA 运行 `BusinessTest.relayPreservesFramesAndErrors`。先预测 alice 和 bob 分别会收到什么，再把 PyCharm 里的 `break` 删除，看完本次观察窗口内的全部事件。

::: details 展开参考解法与验收结果
Java 测试用本机随机端口返回固定的两帧数据，断言包括中文、换行和空行在内的字节数组完全相同。换成 bob 请求同一任务应得到 404 和 JSON。这个测试能查出编码破坏与错误状态丢失，无法证明每帧到达耗时。

实际联调中删掉 `break` 即可继续读取。最后一条消息也可能仍在 RUNNING，此时用 GET 补查。若只能在最后一次性看到全部输出，先给 `sink.flush()` 下断点，区分 Python 未及时产出、Java 缓冲和客户端一次性读取这三种情况。
:::

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [SSE 的编码与事件解析规则](https://html.spec.whatwg.org/multipage/server-sent-events.html) · [EventSource 的构造参数](https://developer.mozilla.org/en-US/docs/Web/API/EventSource/EventSource) · [HTTPX 流式读取](https://www.python-httpx.org/quickstart/#streaming-responses)
