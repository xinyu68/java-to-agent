# 接入 Python Agent 与审批工作流

上一章的 Java 服务已经可以提交任务、查订单和写工单。现在让 Python 决定还缺什么证据，什么时候需要人看报告。我们用同一批输入，分别从图执行、任务持久化和人工审批三个角度观察。

```json
{"orders":["A17","T30","P40","A17"],"minute":20}
```

## 第一步，先写出期望报告

| 单号 | 调查时必须核实的事实 | 规则 | 结果 |
|---|---|---|---|
| A17 | 普通、已支付、发放查空 | A1，超过 15 分钟 | review |
| T30 | 普通、已支付、发放状态未知 | 缺少确定事实，不能继续推断 | unknown |
| P40 | 预售、已支付、发放查空 | A2，核对约定日期 | presale |
| 第二个 A17 | 本批已经处理 | 复用第一项 | 不新增结果 |

三个不同层次的去重要分开看。这里按订单号保持第一次出现的顺序，处理**一份请求里的重复**。提交时的请求键用于跨 HTTP 重放。Java 的主键负责约束工单落库。

## 第二步，接入一张能解释结论的图

核心调用只有以下几行。启动 Java 业务服务后，在 PyCharm 根目录运行即可只读调查，不写工单，也不依赖 Python API 进程。

```python [inspect_batch.py]
import asyncio

from hybrid.bridge import routed
from multi_case.graph import Batch, build, run

async def main():
    batch = Batch(orders=["A17", "T30", "P40", "A17"], minute=20)
    async with routed("alice", "http://127.0.0.1:8021") as tools:
        rows = await run(build(tools), batch)
        for row in rows:
            rule = row["facts"].get("search_rules", {})
            print(row["order"], row["status"], rule.get("id", "-"))

asyncio.run(main())
```

```text
A17 review A1
T30 unknown -
P40 presale A2
```

图内部通过 `Send` 分发去重后的订单，最后按输入顺序聚合。调查角色只能读订单、支付和发放，规则角色只拿到必要的商品类型。`search_rules` 继续使用前面建立的可见文档过滤与 BM25 检索，核对 A1、A2 的编号和正文。先验证证据再形成建议。默认选择器固定选取允许范围内的第一项，便于反复验证相同输入。

::: details 需要看懂图如何分发与合并时，展开完整实现
<<< @/../examples/multi_case/graph.py
:::

## 第三步，给执行过程增加恢复点

单独运行图可以并发调查多单。跨语言 Worker 选择另一种粒度，每次把一个订单交给同一张图，保存后再继续。这样一次崩溃最多需要重放当前尚未保存的只读调查，代价是放弃单个任务内多单并发。

<<< @/../examples/hybrid/worker.py

沿着 `results` 变量走一遍。假设 T30 已保存、P40 尚未开始，进程退出。旧租约到期后，新 Worker 领取同一任务，`attempt` 增加，`seen` 中已经有 A17 和 T30。循环只调查 P40。退出前再次用租约代次检查写入资格，旧 Worker 的迟到结果不能覆盖新进度。

这里有一个容易混淆的区别。证据调用失败时，上层可以生成保守的 `unavailable` 报告。未捕获的执行异常才进入 Worker 的重领逻辑。不要把所有未知结论都变成自动重试，否则故障时会扩大上游负担。

## 第四步，在服务边界停下来等人

这一批至少有一单需要复核。Worker 将状态保存为 `WAITING_APPROVAL` 就可退出，不需要保留一个阻塞的线程等人。人查看报告后，从 Java 入口调用 approve 或 cancel。批准路径经过 `reserve`、Java 唯一写入和 Python 确认，详情见[第 22 章](./consistency)。

::: details 展开 Python API，定位提交、取消、占位、确认和事件流
<<< @/../examples/hybrid/api.py
:::

审批停在任务表里，LangGraph 的职责止于产出证据和建议。若再给图内加一份独立的审批状态，需要额外解决“图里已恢复但业务审批已撤销”的冲突。当前方案只用一个地方决定这次任务可否继续。

::: details 自测 · 为什么查到了 A1 仍不允许 Agent 直接开工单？
A1 说明该情况可以进入复核。读取规则、用户授权、当前业务数据是否仍满足写入条件，是三项不同的判断。模型不能替代后两项。
:::

::: details 面试追问 · 要提高吞吐量，能直接把每个订单放到并发任务里吗？
只做读取可以控制并发。若多个协程拿同一份旧结果列表写回，会互相覆盖。可按订单建立带唯一键的进度明细表，或由单独的聚合器串行提交，再考虑领取代次、取消和部分失败。
:::

## 自己动手

把脚本时钟改到第 15 分钟，再把身份改为 `bob`。每次只改一个量，并记录哪些 Java 查询或规则读取不再需要执行。

::: details 参考解法与验收
Alice 在第 15 分钟得到 `wait / unknown / presale`，没有一单需要复核，Worker 会直接完成。Bob 查询相同三个订单，均为 `not_found`，不应读取支付、物流或规则。可在循环内打印 `list(row["facts"])`，后一次每行都应只有 `query_order`。
:::

**Java + Python 企业 AI 应用综合实战** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [LangGraph 图 API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [多智能体评测](../multi/evaluation) · [全链路验收](./workshop)
