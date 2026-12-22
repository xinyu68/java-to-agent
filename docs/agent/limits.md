# Agent 的执行控制

查询发放超时后，模型连续提出相同调用。每次返回都很快，接口的单次超时设置没有生效机会，整个任务却消耗了大量预算。需要为**任务整体**单独设置停止规则。

## 三个相互独立的限制

| 限制 | 计数单位 | 能避免什么 |
|---|---|---|
| 最大决策轮数 | 每次调用模型 | 一直规划而不执行 |
| 工具上限与去重 | 每个外部动作 | 同一轮提出大量重复查询 |
| 任务截止时间 | 单调时钟 | 请求串联后超过总等待时间 |

下面把时钟变成参数，让测试直接模拟截止时刻。`deadline` 和 `clock()` 必须使用相同起点和单位，真实运行可用 `time.monotonic()`。

## 参数顺序变了算新动作吗

两个字典插入顺序不同，普通 JSON 文本可能不同。先校验参数，再排序键，最后与工具名组成一个可放入集合的元组。

<<< @/../examples/agent_labs/a07_limits.py [agent_labs/a07_limits.py]

```text
duplicate
budget
deadline
```

第一组的两个提议会产生相同的键。第二组根本没有调用额度。第三组在截止时刻就停止。检测器只判断能否开始下一步，无法打断已在运行的网络请求。调用下游时应把剩余时间传给客户端超时设置。

## 并非所有重复都应拒绝

用户约定在十分钟后重查，同一参数可能得到新结果。可以把去重范围限制在一次决策或短时间窗。允许重试时区分同一提议的执行尝试与新的模型调用，失败原因和尝试次数均要可查。

集合只能控制当前进程的重复读取。跨进程写入需要[业务幂等键](./idempotency)。

::: details 自测 · 两次参数分别省略默认值和显式传默认值，排序能解决吗？
不能。先用同一版输入模型校验并填充默认值，再从标准化结果生成键。
:::

::: details 面试追问 · 如何防止 SDK 和业务层相互放大重试？
明确每一层的总尝试次数。若两层都尝试三次，最坏有九次下游调用。把预算集中在一处，记录实际请求数。
:::

## 已经等在网络上，谁负责把任务停下来

先给任务 2 秒总预算，每次选路与读取各限 0.5 秒。已用 1.8 秒才发出下一次请求，即使单次还允许 0.5 秒，也只剩约 0.2 秒可等。若只在发请求前比一次时间，卡住的调用仍可能继续等待。

```python [异步服务内调用 · 传入返回协程的 read 函数]
import asyncio

async def bounded_read(read, deadline):
    loop = asyncio.get_running_loop()
    if loop.time() >= deadline:
        return "deadline"
    try:
        async with asyncio.timeout_at(min(deadline, loop.time() + 0.5)):
            return await read()
    except TimeoutError:
        return "unknown"
```

外层用同一个事件循环的 `loop.time() + 2` 创建绝对截止时间，所有尝试共享它。`TimeoutError` 也可能由下游先抛出，示例统一视为未知。`CancelledError` 应让它继续向外传播。对同步阻塞函数，协程取消不保证底层线程或远端操作已经停下，客户端和下游也需各自的超时控制。

在 PyCharm 运行 `try_agent_runtime.py`，对照[执行轨迹](./trace)与[完整服务](./workshop)。请依次找出三件事。

1. 选到未授权动作时，真正的工具调用次数是否为零。
2. 只读重试时，第二次读取是否再次扣除预算，最终有没有把未知写成 empty。
3. 外部主动取消时，查找工具的 finally 清理记录，再看任务是否向调用方传播取消。

## 跟进两层计时器，算清还剩几次读取

`Limits(total=2, step=0.5, max_reads=5)` 中两项时间的单位都是秒。`choices` 根据已有事实返回下一批允许的工具，`pick_first` 默认选第一个。`read` 异步读取课堂订单，`verdict` 在证据齐全时给出业务判断。把断点放在扣减计数和写入 `facts` 两处。

<<< @/../examples/try_agent_runtime.py#budget [try_agent_runtime.py · 选路与读取各有单步时限]

外层的 `asyncio.timeout` 包围整个任务，内层分别包围选择和单次读取。外层等待到期时，取消会穿过内层，离开外层上下文才转成 `TimeoutError`。普通的单步超时则由相应内层外面的 `except` 处理。下游自己抛出的 `TimeoutError` 在这个例子中也按相应单步失败记账。

| 故障注入 | 能看到的轨迹 | 为什么停止 |
|---|---|---|
| 选择器一直等 | `pick_timeout` | 没有有效动作，零次读取 |
| 返回未开放的建单动作 | `blocked` | 提议被拒，零次读取 |
| 发放读取卡住，余额充足 | `query_delivery#1 → read_timeout → query_delivery#2 → read_timeout` | 两次都失败，返回 unknown |
| 第一项读取卡住，任务总时限更短 | `query_order#1 → deadline` | 全局到期，不再重试 |

在 `demo` 里找 `max_reads=3`。订单和支付分别消耗一次，还剩 1 次。发放调用**发出前**扣成 0。它超时后，第二次尝试在 `remaining <= 0` 就返回，不会再追加一次调用记录。此时调试器里应该看到下面的值。

```text
budget ['query_order#1', 'query_payment#1', 'query_delivery#1', 'read_timeout']
{'query_order': '普通', 'query_payment': 'paid'}
```

第一行由脚本打印，第二行是返回的 `facts`，可将 `status, _` 改成 `status, facts` 后打印。只有 `else` 里的成功读取才写入事实。另一种情况是下游正常返回字符串 `"timeout"`，此时会留下这项明确观察，由业务规则判为未知。两条路径都不能写成 `empty`。

## 谁取消，谁负责清理

<<< @/../examples/try_agent_runtime.py#cancel [try_agent_runtime.py · 收到进入信号后再取消]

`entered` 相当于一次性的到达通知，确保支付调用已经在等待，再由外层任务执行 `task.cancel()`。`pause` 的 `finally` 先追加清理记录，`run` 记录后重新抛出，创建子任务的一方最后用 `await task` 确认退出。不要靠固定睡眠碰运气。

```text
cancel ['query_order#1', 'query_payment#1', 'closed', 'cancelled']
```

把 `finally` 漏掉，可能遗留连接或许可。把 `CancelledError` 当普通失败吞掉，调用方会误以为拿到了正常返回。后面服务里的“取消等待审批的任务”是另一种操作，需要校验身份和持久化状态，不能靠取消当前协程撤回已经写入的工单。

::: details 思考 · 取消之后马上重发相同请求安全吗？
只读也要看限额和数据时效。写入必须先凭幂等键核对之前的结果。客户端断开、协程取消和业务操作回滚是三个独立事件。
:::

## 自己动手

在 PyCharm 中运行 `agent_labs/a07_limits.py`。传入两个不同查询，令 `limit=1`。再把第二个改成第一个的副本。

::: details 展开参考解法与验收结果
先返回 budget，后返回 duplicate，因为示例先查重复再查数量。这条优先级影响统计口径，记得在回归测试固定下来。
:::

**从零实现一个 Agent** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Python 3.12 任务取消与超时](https://docs.python.org/zh-cn/3.12/library/asyncio-task.html) · [故障处理](https://docs.langchain.com/oss/python/langgraph/fault-tolerance) · [工作流与 Agent](https://docs.langchain.com/oss/python/langgraph/workflows-agents)
