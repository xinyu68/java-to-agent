# 跨语言流式输出

> 页面显示 RUNNING。网络断开后，Worker 又完成了两笔订单。用户重开页面，应该重发提交请求、重放每个事件，还是重新读取任务？

本章将 Python 的任务状态事件经 Java 转给客户端。用户看见的是**同一个任务的多次快照**。每一帧都有完整的当前状态，可以跳过早期画面。若内容换成模型逐字输出，每一段可能只含新增文本，丢一段就可能改变整个答案。这两种流需要不同的恢复策略。

## 浏览器断开后，任务能继续走多远

假设页面停在 RUNNING，服务端已经把结果保存到 WAITING_APPROVAL。重新查询能直接看到待审批状态，无需回放中间的每一帧。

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

### 四次观察为什么只发三个事件

下面用列表代替数据库，以便直接看懂发送条件。`events` 是一个[异步生成器](../engineering/asyncio#从创建协程到关闭分页流)。每次走到 `yield`，它把一条记录交给下面的 `async for`，等调用方需要下一条时才继续往下执行。`return` 表示本次流结束。

```python
import asyncio

async def events(snapshots):
    last = None
    for row in snapshots:
        marker = (row["status"], row["attempt"], len(row["results"]))
        if marker != last:
            yield row
            last = marker
        if row["status"] not in ("QUEUED", "RUNNING"):
            return
        await asyncio.sleep(0.1)

async def main():
    rows = [
        {"status": "RUNNING", "attempt": 1, "results": []},
        {"status": "RUNNING", "attempt": 1, "results": []},
        {"status": "RUNNING", "attempt": 1, "results": ["A17"]},
        {"status": "WAITING_APPROVAL", "attempt": 1, "results": ["A17"]},
    ]
    async for row in events(rows):
        print(row["status"], row["attempt"], len(row["results"]))

asyncio.run(main())
```

```text
RUNNING 1 0
RUNNING 1 1
WAITING_APPROVAL 1 1
```

第二次读取和第一次完全相同，`marker == last`，所以跳过。第三次虽然还在运行，但结果列表从零条增到一条，照样发送。第四次状态切换到待审批，先发出最后一帧再结束。程序停止发送事件不等于取消审批。

在实际的 `hybrid/api.py` 中，第一份记录来自授权后的 `first`，随后通过 `await asyncio.to_thread(get, uid, user)` 读取下一份快照，避免在事件循环里直接等待同步数据库查询。发送时会把字典包成 `ServerSentEvent(event="status", data=row)`。

每条连接最多观察 40 轮，`await asyncio.sleep(0.1)` 在轮次间让出执行机会。空闲时约 4 秒，实际还要加上读库与调度耗时。任务进入待审批、审批中、成功、失败或取消状态时，发出当前快照就结束。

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

## 第一帧就断开，下一次 GET 会读到什么

这个例子沿用 [Java 和 FastAPI 两个进程](./java-client)。下面的脚本会创建自己的任务，首次读到一个完整快照后主动关闭连接，再做一次普通 GET。只处理本教材的单行 JSON 格式，不作为通用 SSE 解析器使用。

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

一次本机实测中，两次都读到排队。查询发生在 Worker 领取之前，所以没有新进度。

```text
事件 QUEUED 0
查询 QUEUED 0
```

如果第一次订阅时任务已完成调查，两行都可能是 `WAITING_APPROVAL 2`。能否恢复正确的任务，比是否观察到每个中间状态更重要。

在 Windows 上提前关闭流时，Python 控制台偶尔可能记录 `ConnectionResetError: [WinError 10054]`。先核对报错时间是否刚好对应主动断开，再用相同的任务编号查询。若 GET 能返回，任务也继续推进，说明这次断线没有终止调查。若完整读完事件也反复报错或查询失败，继续检查 Java 转发日志和 API 进程，不能直接忽略异常。

::: details 浏览器用 new EventSource(url) 能直接运行本练习吗？
本例要求身份头。原生 EventSource 构造器没有设置任意请求头的参数，`withCredentials` 也不能添加 `X-Demo-Key`。可选择支持请求头的流式客户端，或为真实同源 Web 应用设计会话认证。不要把长期凭据放进 URL。原生 EventSource 还有自动重连行为，业务已结束时应主动关闭。
:::

::: details 用户断开后是否应该停止模型生成？
先判断任务的归属。只为当前连接生成的临时文字，可以转发取消信号并释放模型资源。已受理的持久调查任务可能还需要交付结果，断开订阅不代表撤销委托。用户单独取消时，还应判断是否已进入不可撤销的写操作阶段。
:::

## Java 收到超时，Python 还会工作吗

要先找到等待的是哪个调用。下面三种场景都会让用户暂时看不到结果，但后续动作不同。

| 时间点 | Java 或浏览器所见 | Python 一侧能证明什么 | 如何继续 |
|---|---|---|---|
| 请求参数送到 FastAPI | 非法的严格整数得到 422 | 业务端点未接收这份输入 | 修正请求，不重试原数据 |
| Java 等待下游响应超过预算 | 还没发出正文时可返回 504 | 仅凭 504 不知道任务是否已保存 | 用原请求的幂等键或已知任务号核实 |
| 已经转发状态帧，用户关闭页面 | 订阅结束，不能把已发出的 200 改写成 504 | 流的读取与后台任务各有生命周期 | 按任务号重新查询，确需取消时另发取消请求 |

第一种和第二种可对照 `verify_hybrid_paths.py`。它把 `minute` 分别设为 `20.0`、`"20"`、`20`，结果是 422、422、202。另一个慢服务只用来复现 504，不能据此推断已有任务写入。若请求确实发出后回执丢失，[综合实验](./workshop)会从原始审批标识追回工单。

Java 转发器在读写完成或发生异常时离开 `try` 资源块，关闭它持有的上游响应。浏览器断开到 Java 下一次发现写失败之间可能有延迟。Python 端只有感知断连才开始清理对应的流。[第三篇的四条记录](../fastapi/sse)展示清理与完整交付的差别，[第二篇的取消实验](../engineering/bounds)解释了为何等待结束不能单独证明后台工作已停止。

## 为什么错误响应不能按事件流继续读

`BusinessTest.relayPreservesFramesAndErrors` 用本机 HTTP 替身返回两帧，一帧 RUNNING，下一帧 WAITING_APPROVAL 带有中文“复核”。Java 入口把前后的字节逐个比对，状态为 200，类型为 `text/event-stream`。

换成无权访问的 Bob，同一地址得到 404 和普通 JSON。这个分支直接转交错误，客户端的 `raise_for_status()` 在读事件之前就停下。若网关一律写 200，客户端可能等不到任何事件，还把权限错误误判为网络中断。

两帧完整到达只证明传输内容没变。要证明首帧没有被代理拖到最后，还需要[第九篇的实际到达顺序对照](../production/runtime)。

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [SSE 的编码与事件解析规则](https://html.spec.whatwg.org/multipage/server-sent-events.html) · [EventSource 的构造参数](https://developer.mozilla.org/en-US/docs/Web/API/EventSource/EventSource) · [HTTPX 流式读取](https://www.python-httpx.org/quickstart/#streaming-responses)
