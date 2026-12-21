# Agent 执行追踪与成本控制

同一个答案，今天比昨天慢了两秒。先确认时间花在排队、模型请求、工具调用还是等待人工。只记录最终耗时无法定位变化。

## 最小可追踪单元

每个任务有 task_id，每次执行有 run_id，每个动作有可关联的 call_id。像排查 RPC 一样，要能沿着一次调用区分开始、结束、错误和重试。建议存动作、状态、耗时、用量和脱敏后的证据编号。请求体与回答原文未必需要落日志。

综合接口的 `trace` 返回 plan、tool、decision，以及可能出现的 approval 和 ticket。tool 事件的 ms 是本机实测读取耗时。脚本模式没有供应商用量，不据此估算真实模型费用。

## 用一组假设数据算预算

假设每百万输入 token 费用为 2，每百万输出 token 费用为 8，两次模型调用之间有一次只读查询。所有数字都是教学样本，不对应任何供应商报价。

<<< @/../examples/agent_labs/a24_trace.py [agent_labs/a24_trace.py]

```text
串行毫秒 425
730 100 模拟费用 0.00226
能否再预留 0.001 False
```

输入是 300 + 430，输出是 40 + 60。两轮上下文存在重叠，也要按每次实际计量累加。把 730 × 2 和 100 × 8 相加再除以一百万，得到 0.00226。剩余预算 0.00074，不足以给下一次预留 0.001。

## 哪些数字不能直接相加

串行例子可以加耗时，并行任务需要看从开始到结束的实际时间与关键路径。人工等待时长单列。缓存输入、不同模型、不同计费项目也需分类处理。拿不到用量时记未知，不能用 0 美化报表。

需要集中追踪时可将相同字段映射到 LangSmith 等平台。先明确数据授权、脱敏和保留期限。课堂案例直接读本地 trace，不要求云账号。

::: details 自测 · 为什么每次调用前要检查剩余预算？
结束后再统计只能解释超支。调用前结合最大输出和剩余额度预留，可以提前结束、缩短上下文或转人工。
:::

::: details 面试追问 · 多个并行工具同时抢最后一份预算怎么办？
对预算执行原子预留，失败就不启动新调用。完成后按实际用量结算，并处理超时未返回时的占用。
:::

## 在途查询怎样停，怎样证明停了

在 PyCharm 运行 `try_agent_runtime.py`。这条异步实验复用订单工具和判定规则。它与 `/cancel` 处理的等待审批任务分开，便于观察真正仍在等待的协程。只读请求单步允许两次尝试，整个任务默认最多消耗五次读取。选择器与工具等待都受总时限约束。

<<< @/../examples/try_agent_runtime.py#budget [try_agent_runtime.py · 计数与超时]

```text [四次运行，保留关键轨迹]
review ['query_order#1', 'query_payment#1', 'query_delivery#1', 'search_rules#1']
blocked ['blocked']
unknown ['query_order#1', 'query_payment#1', 'query_delivery#1', 'read_timeout', 'query_delivery#2', 'read_timeout']
cancel ['query_order#1', 'query_payment#1', 'closed', 'cancelled']
```

第三条里已经花掉四次读取，还剩一次。发放已经连续超时两次，因此直接停在 unknown。不能把余额用在查询条款上，因为关键的发放事实仍然缺失。第四条里，付款工具刚进入等待，就收到了调用方的取消。

::: details 取消实验为何用 Event，不靠 sleep 猜测时机？
<<< @/../examples/try_agent_runtime.py#cancel [try_agent_runtime.py · 在付款读取中取消]

先等待 entered，再发出 cancel，最后 await 子任务。finally 记下 closed，外层捕获后记录 cancelled 并继续抛出。断言后续没有发放和规则调用。远程调用即使本地已取消，也可能在对端执行完毕，应按请求号核对。参见 [asyncio 的取消与超时](https://docs.python.org/3.12/library/asyncio-task.html#task-cancellation)。
:::

## 自己动手

在 PyCharm 中运行 `agent_labs/a24_trace.py`。把任务预算改为 0.004。再把第二次输入从 430 提高到 1430。

::: details 展开参考解法与验收结果
第一次修改后可以预留。第二次多出 1000 输入，费用变为 0.00426，连原预算都已超出，应拒绝新的预留。使用 Decimal 字符串构造避免浮点表示干扰临界比较。
:::

**Agent 服务化与工程实践** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Agent 测试](https://docs.langchain.com/oss/python/langchain/test) · [轨迹评估](https://docs.langchain.com/langsmith/trajectory-evals) · [LangGraph 流式事件](https://docs.langchain.com/oss/python/langgraph/streaming)
