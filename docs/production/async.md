# AI 长任务的接口设计

用户在手机上点了“开始排查”，网络随即断开。服务端可能已经登记了任务，客户端却没收到任务号。用户再次点击时，系统如何区分“重试刚才的提交”和“确实想再查一次”？

## 把提交和取结果分成两个请求

当一次调查需要排队、调用多个工具或等待审批时，把它当作有生命周期的资源处理。示例为同一次提交生成稳定的 `Idempotency-Key`。调用方应在第一次发送前保存这个键，重试时复用。

```http
POST /tasks HTTP/1.1
Host: example.invalid
Content-Type: application/json
Idempotency-Key: submit-1

{"order":"A17","minute":20}
```

服务受理后返回一个可查询的地址。`202 Accepted` 只说明请求已被接受，后续仍可能失败。下面的 Location 是本接口主动提供的约定。

```http
HTTP/1.1 202 Accepted
Location: /tasks/J1
Content-Type: application/json

{"task_id":"J1"}
```

稍后调用 `GET /tasks/J1`。查询本身可以返回 HTTP 200，而响应体中的任务仍处于 QUEUED。还要再分一层，任务成功生成报告时，订单依然可能需要人工复核。

## 用 TestClient 复现一次响应丢失后的重提

下面连续提交 A17、A17、P40，三个请求使用同一个键。第二次故意忽略第一次得到的任务号，模拟客户端没有收到回复。FastAPI 自动把 Python 参数 `idempotency_key` 对应到请求头 `Idempotency-Key`。

<<< @/../examples/production_labs/p05_async.py [production_labs/p05_async.py]

```text
202 /tasks/J1
202 /tasks/J1
409 -
{'status': 'QUEUED'}
{'status': 'SUCCEEDED', 'report': 'review'}
```

- 同键、同一份已校验输入，返回原任务 J1。
- 同键但订单号变化，返回 409，不能修改原任务或让用户误读另一笔订单。
- 最后两行展示 Worker 完成前后的查询。`complete` 是测试函数，没有暴露给外部调用者。SUCCEEDED 仅说明这份调查报告已生成，review 表明建议后续交给人工。

这里沿用单订单输入，便于聚焦接口语义。TestClient 运行了实际的 FastAPI 路由和参数校验，内存中的任务与执行函数都属于本次演示。

对照[本篇综合项目](./workshop)时请注意两个差异。完整接口沿用第八篇的批量请求体，例如 `{"orders":["A17"],"minute":20}`。它从响应体读取 task_id 后拼出查询路径，不依赖本章示范的 Location 响应头。

## 把单进程练习改成可恢复的提交协议

示例里的 Lock 只能协调当前进程的线程。多个 API 进程各有一份字典，进程退出后任务也会丢失。真实流程要在受理响应之前提交任务记录。

1. 从可信认证上下文取得主体。按主体、操作类型和提交键建立唯一约束，保存校验后的规范化请求或其摘要。
2. 让插入任务与登记提交键在同一事务中完成。并发冲突时重新读取已有记录，核对输入是否相同。
3. 让 Worker 从已提交记录领取工作。读进度、取消任务和接收事件时都要再次校验访问范围。
4. 明确幂等键保留期限。对同一订单发起一次新的调查，应使用新的提交键。任务号用于后续查询，提交键用于首次响应丢失后的识别。

## 接口要一直保持连接吗

短小、时间可控的查询可以直接返回报告。长任务可以先用轮询获取状态，给间隔设上限并在终态停止。需要实时展示步骤时，可以用 [SSE](../agent/stream) 推送进度，重连时再按事件编号续读或查询最新状态。断开连接和主动取消任务需要分开处理。

FastAPI 的 BackgroundTasks 适合在响应后执行轻量工作。Java 服务在 Controller 里提交一个进程内线程池任务也很方便。但要保障进程重启后仍能找到已经接受的任务，还需要[持久化记录](./state)和[独立消费机制](./queue)。

::: details 自测 · 两次查询同一笔订单，第二次想看到十分钟后的最新结果，应该复用原提交键吗？
这是新的业务调查，应使用新键。若调整 minute 却复用旧键，本章会返回 409。网络重试原请求才应复用。
:::

::: details 面试追问 · 为什么不直接用订单号做唯一键？
同一订单可能在不同时点、不同业务意图下被调查多次。订单号描述对象，提交键描述一次操作，还应结合发起主体和操作类型校验。
:::

## 自己动手

在 PyCharm 运行 `production_labs/p05_async.py`。观察相同提交键下的第三次请求，再尝试为 P40 单独分配新键。最后省略提交键观察参数校验。

::: details 展开参考解法与验收结果
把下面的代码放在 `with TestClient(service) as client:` 块内，接在原有请求之后。

```python
body = {"order": "P40", "minute": 20}
new = client.post("/tasks", headers={"Idempotency-Key": "submit-2"}, json=body)
assert new.status_code == 202 and new.json()["task_id"] == "J2"
assert client.post("/tasks", json=body).status_code == 422
```

两个断言均应通过。J1 的记录仍然是原来的 review。省略必填请求头时，FastAPI 会在进入提交逻辑前拒绝请求。
:::

**Agent 长任务与异步执行系统** · [本篇目录](../catalog#production) · [实验环境与复现](../reference#production)

延伸阅读 · [RFC 9110 的 202 语义](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.3.3) · [FastAPI 后台任务](https://fastapi.tiangolo.com/tutorial/background-tasks/) · [FastAPI 接口测试](https://fastapi.tiangolo.com/tutorial/testing/)
