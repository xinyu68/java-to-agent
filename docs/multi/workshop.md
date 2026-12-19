# 综合实战 · 企业级多智能体业务调查助手

> 三笔订单都扣款了，用户说一直没收到。能不能一起查清楚，告诉我哪些需要人工跟进？工单里 A17 写了两遍。

这次从一个真实的 HTTP 接口契约出发。请求中的订单号是用户提供的线索。“都扣款了”只是一句描述，程序仍要逐笔核实。课堂时间固定在 10 点这一小时，minute 表示从 10:00 起经过的分钟数。

## 先看完整输入和结果

```json
{
  "orders": ["A17", "T30", "P40", "A17"],
  "minute": 20
}
```

FastAPI 收到这份 `POST /investigations` 请求后，按首次出现顺序返回三项结果。课堂身份默认为 Alice。响应还包含 evidence 字段，可以追到当时返回的凭据。

| 订单 | 关键事实 | 最终建议 | 不能做什么 |
|---|---|---|---|
| A17 | 已支付、发放查空、A1 允许 15 分钟 | review，等待人工确认 | 未经批准建工单 |
| T30 | 已支付、发放查询超时 | unknown，等候补查 | 推断未发放或套用宽限期 |
| P40 | 已支付、发放查空、预售 A2 | presale，核实约定发货日期 | 按普通商品超期处理 |

先在纸上把 minute 改为 15。只有 A17 应改成 wait。因为条款写的是“超过”宽限期，刚好第 15 分钟仍在范围内。

## 在 PyCharm 一次跑通

按[第八篇实验说明](../reference#multi)打开工程根目录，右键运行 `verify_multi.py`。它使用 TestClient 在进程内发起 FastAPI 请求，再调用官方 MCP 客户端和同进程的只读服务。无需手动启动服务、申请密钥或访问数据库。

<<< @/../examples/verify_multi.py [verify_multi.py]

第一段应逐行得到下面的结果。

```text
A17 review 已超过宽限期，未查到发放记录，等待人工确认。
T30 unknown 发放查询超时，状态未知，保留请求编号稍后重查。
P40 presale 预售商品，请核对约定发货日。
```

第二段比较三种策略。在本次离线验收中，各方案都通过了完整的状态与证据检查。平均毫秒数由程序现场打印。

| 策略 | 开发题 | 开发题读取数 | 预留题 | 预留题读取数 |
|---|---:|---:|---:|---:|
| fixed，固定工作流 | 20/20 | 94 | 10/10 | 86 |
| single，单角色按需选择 | 20/20 | 82 | 10/10 | 75 |
| team，分角色调查与评审 | 20/20 | 82 | 10/10 | 75 |

这组输入不足以证明多智能体更好。按需单角色已经能正确处理所有样本。**对于这组固定规则，优先考虑单角色方案。** 当团队需要独立的规则审查职责，或不同任务要隔离工具和上下文时，再测量分工能换来多少额外收益。

## 逐层看清这份报告怎么产生

### 一、接口确定身份与输入范围

`Batch` 限制订单数量、编号格式和业务时间。身份通过 FastAPI 的依赖注入进入每次请求，不能在 JSON 里传入 owner。为了复用第六篇，演示用 `demo-a` 和 `demo-b` 切换合成身份。这个入口只适合本机教学，实际服务需要真实认证。

<<< @/../examples/multi_case/api.py [multi_case/api.py]

接口只返回订单、结论、建议和通过核对的业务证据。内部轨迹不直接发给调用者。`not_found` 同时覆盖订单不存在和当前身份不可见两种情形。

### 二、LangGraph 按订单分发

图在批次层工作。首次出现的每个订单号产生一份 Send 任务，节点只接收这一笔的订单号和时钟。客户端通过闭包绑定在图外，汇总节点检查缺项、错单和重复项。

::: details 展开输入模型、分发和汇总代码
<<< @/../examples/multi_case/graph.py [multi_case/graph.py]
:::

### 三、应用控制决策边界，角色提出有限动作

同一个调查节点在不同模式下使用不同策略。固定流程在确认可见后读取全部字段。单角色和协作模式复用[第六篇的选择约束](../agent/workshop)。协作模式由程序监督路由，调查员只能读取订单、支付与发放，专员只能检索条款，评审员不能调用业务工具。

以 A17 为例，调查员从普通、paid、empty 得到三个事实。专员读取 A1 并决定是否引用，评审员只看到必要的结论、时间和依据。它可以暂缓展示建议，却不能批准建单。任何未被当前候选集合允许的动作都不会被执行。

::: details 展开角色权限、读取校验与结果评审
<<< @/../examples/multi_case/team.py [multi_case/team.py]
:::

### 四、复用已有工具和规则

读取会经过[第七篇的 MCP 工具](../mcp/workshop)，服务端先检查订单可见性。规则查询复用[第五篇的检索逻辑](../rag/hybrid)，在可见文档中用 BM25 召回并核对指定条款。客户端只接受课堂版本中核准的编号和原文。真实系统还需要按租户和时间绑定规则版本。

默认 `first` 总是选择第一个合法动作，用于复现路由和测试权限。图、检索和工具调用都实际执行。需要观察模型如何选择时，可以单独运行[上一章的选修实验](./cost)，它不会替换应用的硬约束。

## 从一次故障开始调试

| 现场现象 | 先查哪个值 | 期望如何处理 |
|---|---|---|
| T30 也进入了规则查询 | delivery 是 empty 还是 timeout | 按需路径应在 timeout 处停止 |
| 同一批中某单缺少订单号 | 该单的 trace 是否有 invalid_payload | 该单 unavailable，其他单继续 |
| A1 编号正确但正文不同 | 检查固定版本的核准原文 | conflict，不向后续角色转发 |
| B01 在 Bob 身份下可见但无可用条款 | search_rules 是否为空对象 | no_evidence，不能借用其他主体的规则 |
| 回复正确但被评分器拒绝 | 调用角色、步骤、重复读取、证据 | 对照[评分器](./evaluation)逐项定位 |

可预期的工具校验失败在单笔内处理。进程终止、模型服务不可用等未捕获故障仍可能中断整个批次。当前接口不保存跨进程检查点。若要增加恢复，先在[第 20 章](./recovery)确认哪些调用允许重放，再为每个主体和批次生成独立线程标识。

::: details 自测 · 直接把一笔 review 的结果转交建单工具可以吗？
不可以。review 只是建议复核。可信应用要展示证据，收到真实授权，重新核对状态，最后通过幂等的写入流程执行。可以对照[第六篇的完整审批](../agent/workshop)。
:::

::: details 面试追问 · 如何做一个五分钟的架构演示？
先用三单展示不同结论，再换身份证明隔离，故意让规则正文不符展示冲突。最后给出相同题集的三种策略对照，指出哪部分减少了读取，哪部分增加了评审步骤，并说明哪些指标还没有上线测量。
:::

## 自己动手

在 PyCharm 中给 `examples` 工程根目录新建个人练习文件。先独立写一个 TestClient 请求，使用默认身份查询 `["A17", "B01", "A17"]`。然后把请求头切换为 Bob，保持请求体不动。最后尝试在请求体中添加 owner。

::: details 展开参考解法与验收结果
```python
from fastapi.testclient import TestClient
from multi_case.api import app

body = {"orders": ["A17", "B01", "A17"], "minute": 20}
with TestClient(app) as c:
    for key in ("demo-a", "demo-b"):
        reply = c.post("/investigations", json=body, headers={"x-demo-key": key})
        reply.raise_for_status()
        print([item["status"] for item in reply.json()])
    print(c.post("/investigations", json={**body, "owner": "bob"}).status_code)
```

```text
['review', 'not_found']
['not_found', 'no_evidence']
422
```

两次都只能看到本人可见的订单。客户端额外声明 owner 时输入校验直接拒绝。若得到的是三项结果，回到 dispatch 检查去重位置。
:::

::: details 展开综合项目的自动化测试
<<< @/../examples/tests/test_multi.py [tests/test_multi.py]
:::

**评测、优化与综合实战** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [FastAPI 的 TestClient](https://fastapi.tiangolo.com/zh/tutorial/testing/) · [LangGraph 工作流与智能体](https://docs.langchain.com/oss/python/langgraph/workflows-agents) · [协作模式选择](https://docs.langchain.com/oss/python/langchain/multi-agent)
