# 跨服务超时、重试与熔断

客服提交一批调查，Java 很快返回任务号，几分钟后系统却出现大量物流查询。追踪发现，同一个 A17 在不同位置都有“失败后再试一次”的逻辑。**每个位置只多试一次，为什么最底层却可能收到 8 次请求？**

## 先区分三种看上去像超时的情况

| 看到的现象 | 已知事实 | 第一反应 |
|---|---|---|
| HTTP 200，T30 返回 `timeout` | 本次接口完成，查不到确定的发放状态 | 保留 `unknown`，不能按查空处理 |
| Python 等不到 Java 的 HTTP 响应 | 本次没有收到有效结果 | 判断是否瞬时故障、是否还有预算 |
| 审批建单后 Java 返回 504 | 写入可能已经发生 | 按原任务和业务键查证，避免新建第二张工单 |

第一行是业务结果。第二行是远程调用失败。第三行还涉及一次可能已经提交的写入。把三者统一交给“捕获异常后重新执行整个任务”，会扩大影响范围。

## 重试次数为什么要相乘

假设 Worker 可以重新执行一次，工具层和 HTTP 客户端也都最多额外重试一次。一次 Worker 执行会触发两轮工具尝试，每一轮又可能发两次 HTTP。只有每层都失败并用完次数、且没有保存可复用的进度，才会达到这个理论上限。

<HybridLab mode="retry" />

默认值下，三层各尝试 2 次，上限为 8 次。若只看时间，每次占满 200 ms，两次尝试之间等待 50 ms，预算为 700 ms，那么三次正好是 `200 + 50 + 200 + 50 + 200`。第四次已经没有空间。

点“只在 HTTP 层重试一次”。此时最多请求两次，耗时 450 ms，剩下 250 ms。保留剩余时间给调用者生成报告、保存任务或明确返回错误。

## 写一个可测试的预算计算器

下面的纯函数按最保守的完整尝试计算。它既不休眠也不发请求。重试参数表示**额外次数**，和一些客户端使用的总尝试次数不同。

```python [attempts.py]
from math import prod


def plan(retries: tuple[int, ...], timeout_ms: int, budget_ms: int,
         pause_ms: int = 50) -> tuple[int, int, int]:
    if timeout_ms <= 0 or min(budget_ms, pause_ms, *retries) < 0:
        raise ValueError("时间与重试参数不合法")
    limit = prod(n + 1 for n in retries)
    used = 0
    attempts = 0
    while attempts < limit:
        cost = timeout_ms + (pause_ms if attempts else 0)
        if used + cost > budget_ms:
            break
        used += cost
        attempts += 1
    return limit, attempts, used


print(plan((1, 1, 1), 200, 700))
print(plan((0, 0, 1), 200, 700))
print(plan((0, 0, 1), 200, 199))
```

```text
(8, 3, 700)
(2, 2, 450)
(2, 0, 0)
```

最后一行选择不启动。这是一种策略，也可以缩短单次上限，前提是剩余时间足够完成有意义的工作。实验使用固定退避方便手算。实际系统里大量客户端同时失败时，可以使用带随机抖动的指数退避，避免大家在同一毫秒重新打向下游。

## 工程里应该在哪一层设限

先画出两条时间线。Java 返回 202 以后，前端请求的受理时限已经结束。Python 后台的任务另有交付时限，包含排队、查询、模型和保存。不能拿同一个浏览器连接的读超时代表任务的全部预算。

课堂配套工程可以在 PyCharm 中按照以下顺序阅读。

1. `hybrid/bridge.py` 的 `httpx.AsyncClient` 对 HTTP 阶段设置超时。获取连接池槽位、建立连接、写入和读取分别有等待限制。持续分块返回数据时，单次读取都很快，整个响应仍可能很慢。参见 [HTTPX 的四类超时](https://www.python-httpx.org/advanced/timeouts/)。
2. `hybrid/worker.py` 的 `asyncio.timeout` 包裹一次订单调查，约束该协程在范围内的等待时间。取消远程等待不会撤销 Java 已经提交的业务操作。参见 [Python 3.12 的超时与取消](https://docs.python.org/3.12/library/asyncio-task.html#timeouts)。
3. `production/jobs.py` 控制任务领取次数和租期。Worker 退出后，接管者会先跳过已保存订单。重新领取的单位是一项任务，HTTP 重试的单位是一次调用。

算例里的 700 ms 是一笔独立的教学预算。真实上线还要记录总截止时间，进入下一步前按当前剩余预算重新计算。进程内可使用单调时钟测量耗时，不要直接把一个进程的单调时钟读数当作另一个主机上的绝对时间。

## 超时、熔断与隔离各解决什么

假设 Java 同时处理订单查询和长时间等待的 SSE 订阅。若两者共用一个被订阅占满的资源池，新增调查甚至无法开始。此时只缩短物流调用的超时，可能完全没有效果。

| 机制 | 要回答的问题 | 典型做法 |
|---|---|---|
| 超时 | 这一次还能等多久 | 约束取连接、读写和完整任务 |
| 重试 | 当前请求值得再做一次吗 | 只对明确可重试的操作，在指定层有限重试 |
| 隔离 | 多少慢调用会挤占其他功能 | 分开长连接和短请求，设置并发上限和队列上限 |
| 熔断 | 下游整体异常时还继续发请求吗 | 统计窗口满足条件后暂时拒绝调用，再少量探测 |

使用 Resilience4j 阅读配置时，`maxAttempts=2` 已经包含初次调用。熔断器关闭时允许请求并统计结果，打开时快速拒绝，半开时仅放行受限探测。**熔断器的滑动窗口不能替代并发隔离**。限制同时执行的调用数，还要单独配置 Bulkhead，或设计受限的执行器与连接池。这里讲配置含义，课堂工程没有自动启用这些组件。

::: details 自测 · 下游返回 422，预算还够再试两次，要不要继续？
先检查请求契约。原样重发通常不会消除字段错误。若是 429，应结合服务端的等待提示、总预算和限流范围判断，不能无条件马上重试。
:::

::: details 面试追问 · 为什么 Java 的连接池等待超时增加，物流服务的请求量反而没变？
请求可能在本地就拿不到连接。先看池内活跃连接、等待队列和每个路由的上限，再对照下游是否收到请求。若长期订阅占住所有槽位，应该把不同用途的连接隔离开。
:::

## 自己动手

在 PyCharm 运行 `attempts.py`。把总预算从 700 ms 改成 699 ms，再把退避从 50 ms 改成 49 ms。先写下两个结果，然后用断言检查。

::: details 展开参考解法与验收结果
```python
assert plan((1, 1, 1), 200, 699) == (8, 2, 450)
assert plan((1, 1, 1), 200, 699, 49) == (8, 3, 698)
```

三次尝试之间只等两次。若第二条算成 747 ms，检查是否把首次请求前也算了一次退避。真实场景里不要为了挤进一次重试就压缩下游恢复所需的等待。
:::

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [Resilience4j Retry](https://resilience4j.readme.io/docs/retry) · [CircuitBreaker](https://resilience4j.readme.io/docs/circuitbreaker) · [Bulkhead](https://resilience4j.readme.io/docs/bulkhead) · [AWS 重试与抖动实践](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)
