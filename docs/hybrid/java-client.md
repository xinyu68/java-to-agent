# Java 调用 FastAPI 服务

> 用户点击“排查订单”。Python 写入任务后，Java 还没收到响应，HTTP 连接就断了。前端再点一次会不会多排一次队？

前面的[首次联调](./first-call)由 Python 读 Java。现在方向反过来，Java 受理用户请求，请 Python 创建一个耗时任务。先让 Java 快速取得任务编号，再谈流式进度和审批。

## 一个请求，两段 HTTP

```text
PyCharm 练习脚本 → 8021 /tasks（Java）→ 8020 /tasks（FastAPI）
                ← 202 + task_id   ← 提交事务成功
                                         ↓
                                  Worker 独立执行
```

第一段带一份 JSON 和三个业务相关的头。下面的追踪头只是格式示例，实际练习中可省略，让 Java 创建。

```http
POST /tasks HTTP/1.1
Host: 127.0.0.1:8021
Content-Type: application/json
Authorization: Bearer demo-a
Idempotency-Key: investigate-01
traceparent: 00-0123456789abcdef0123456789abcdef-0123456789abcdef-01

{"orders":["A17","T30"],"minute":20}
```

第二段由 Java **重新构造**。请求目标来自服务配置 `hybrid.python.url`，路由是代码中固定的 `/tasks`，不允许请求体指定上游地址。身份从已校验的 Servlet 请求属性转换为 `X-Demo-Key: demo-a`；幂等键与追踪头继续传递。用户送进来的 Cookie、`X-Lab-Caller`、Host 等头不会照搬。

| 字段 | 作用 | 重试时的处理 |
|---|---|---|
| `X-Demo-Key` | 课堂身份，决定谁能看到任务 | 保持同一用户，不能切换身份 |
| `Idempotency-Key` | 标识一次提交意图 | 重发同一意图复用原键，新意图生成新键 |
| `traceparent` | 关联一次调用 | 新的独立请求可以开启新追踪，不能代替业务键 |
| `task_id` | 持久化任务编号 | 拿到它后优先查询，避免重复提交 |

Python 数据库按 `(owner, key)` 唯一。第一次写入产生 `task_id`。重复键加相同的校验后请求体会复用原记录。更换订单或时间却沿用原键会得到 409。另一个用户使用相同键，是另一份独立的提交意图。

## 为什么本章用传统阻塞客户端

存量服务运行在 JDK 8 和 Spring MVC 上，提交和查询的响应只是小 JSON。这里使用 Apache HttpClient 4.5，把连接池的等待时间、建连超时、读取超时分别设清楚。请求线程等到 Python 确认受理就释放，不承担完整 Agent 调查耗时。高并发长连接还要单独评估，[下一章](./stream-relay)会对比流式转发的资源占用。

业务代码的入口很短。

```java [TaskController.java · 提交入口]
@PostMapping(consumes = MediaType.APPLICATION_JSON_VALUE)
public ResponseEntity<byte[]> submit(HttpServletRequest req, @RequestBody byte[] body)
        throws IOException {
    return python.call(req, "POST", "/tasks", body);
}
```

为什么保留字节？已有 FastAPI 的 `Batch` 是严格的请求契约。若 Java 先把 `"20"` 自动转换成整数 20，再序列化给 Python，原本要拒绝的请求可能通过校验。这个网关只认 JSON 媒体类型和课堂身份，透传原始字节，让 Python 统一执行 [Batch 的结构校验](./contract)。若 Java 要处理业务字段，则应另行设计 DTO 和对应的严格校验。

客户端用共享连接池发出请求，先保留状态码，再读取完整的小 JSON，最后关闭响应对象归还连接。这样冲突响应 409 与输入错误 422 会抵达用户。把每次响应都包进 200 会让重试策略和监控同时误判。

```java [PythonClient.java · 普通 JSON 请求]
ResponseEntity<byte[]> call(HttpServletRequest in, String method, String path, byte[] data)
        throws IOException {
    try (CloseableHttpResponse upstream = http.execute(request(in, method, path, data))) {
        return ResponseEntity.status(upstream.getStatusLine().getStatusCode())
                .contentType(MediaType.APPLICATION_JSON)
                .body(EntityUtils.toByteArray(upstream.getEntity()));
    }
}
```

此版本仅面向受控的小 JSON。`byte[]` 和 `toByteArray` 都会将内容读入内存。若用于文件、大响应或公开入口，应在读取前限制大小、校验上游内容类型，并为长响应换用分段传输。

## 用一次排队算清楚超时

普通请求池限制总共 8 条连接，单个目的地也最多 8 条。假设前 8 个请求还没归还连接，第 9 个已经开始等。

| 配置项 | 教学值 | 从什么时候开始算 |
|---|---|---|
| `connectionRequestTimeout` | 500 ms | 等待从连接池借到连接 |
| `connectTimeout` | 1,000 ms | 需要新建连接时等待连接建立 |
| `socketTimeout` | 4,000 ms | 等待下一段可读数据，约束读取空闲间隔 |

第 9 个请求如果 500 ms 仍未借到连接，甚至没向 FastAPI 发出请求。相反，发生读取超时时，Python 可能已经提交了事务。若上游每隔 3 秒发一小段数据，4 秒读取超时也不能保证总耗时不超过 4 秒。要限制端到端时间，需要单独的总截止时间和取消机制。

::: details 展开实际池配置、请求头选择和响应处理
关注 `pool`、`request` 和 `call`。客户端禁用隐式重试、自动跳转和共享 Cookie，两个连接池在应用停止时一并关闭。`relay` 供下一章使用。

<<< @/../examples/hybrid/business/src/main/java/lab/business/PythonClient.java [PythonClient.java]
:::

## 自己动手，发三次请求

1. 在 IDEA 运行 `business` 工程的 `BusinessApplication`，保持 8021 可访问。
2. PyCharm 打开 `examples`，运行 `main_hybrid.py`，看到 8020 启动。该进程包含教学 Worker。不要同时把第九篇的启动类当成本篇 API。
3. 在 PyCharm 新建 `submit_twice.py` 并运行。每次运行随机生成一个键，三次调用复用它。

```python [submit_twice.py]
from uuid import uuid4

import httpx

headers = {"X-Demo-Key": "demo-a", "Idempotency-Key": uuid4().hex}
batch = {"orders": ["A17", "T30"], "minute": 20}
with httpx.Client(base_url="http://127.0.0.1:8021", timeout=8, trust_env=False) as client:
    first = client.post("/tasks", headers=headers, json=batch)
    first.raise_for_status()
    replay = client.post("/tasks", headers=headers, json=batch)
    changed = client.post("/tasks", headers=headers, json={**batch, "minute": 5})
    uid = first.json()["task_id"]
    print(first.status_code, replay.status_code, changed.status_code)
    print("复用任务", replay.json()["task_id"] == uid)
    print("任务编号", uid)
```

::: details 展开预期结果与排查方法
前两行是 `202 202 409` 和 `复用任务 True`。第三行的编号每次新运行都会变化，留给下一章使用。不要断言前两次返回的 `status` 必须相同，Worker 有可能在两次查询之间完成了一部分工作。

将第一次的 `minute` 改成字符串 `"20"`，断点停在 `first.raise_for_status()` 前，检查 `first.status_code` 为 422。恢复后去掉幂等键，同样为 422。只停 Python 再试一次，本机连接被拒绝时 Java 会给出 502。等待上游数据超时则可能是 504，先查原任务或使用原键重试。
:::

::: details 自测 · 同一条用户请求经过网关，为什么不能每次转发都生成新键？
网关超时并不能推导出服务端回滚。换键会绕开唯一约束，Python 会把重放当作新的调查意图。幂等键要在最早能识别提交意图的位置生成并保留到该次操作结束。
:::

::: details 面试追问 · 如果数据库事务内同步等 Agent 五分钟会怎样？
连接池、请求线程和可能已取得的数据库锁都会被长期占用，负载高时其他订单也受影响。先提交短事务、返回任务编号，后续状态通过查询或事件同步。若本地写和调用另一服务都必须可靠发生，还需要事务消息、发件箱或可恢复的状态转换。
:::

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [Apache HttpClient 的三类超时](https://hc.apache.org/httpcomponents-client-4.5.x/current/httpclient/apidocs/org/apache/http/client/config/RequestConfig.html) · [连接管理](https://hc.apache.org/httpcomponents-client-4.5.x/current/tutorial/html/connmgmt.html) · [异步任务系统](./async)
