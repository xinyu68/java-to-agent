# 实战 · 企业业务异常排查助手

你要给客服交付一个排查服务。用户说“钱已经扣了”，但付款接口暂时无法确认。发放记录为空，宽限期似乎也过了。此时能申请异常工单吗？

先看最容易误判的 X60。即使发放记录为空，也无法证明这笔订单已经扣款。系统必须先核实付款，暂时不能请求审批。下面从这个结论往回看，模型选择、工具读取和最终的写入分别受哪些条件限制。

全部订单都是合成数据。页面给出了判断代码、两条不同的读取路径和重启前后的真实输出。复现使用[配套工程](/workshop.zip)下的 Python 3.12 [实验环境](../reference#agent)，默认不用模型账号。

## 四个请求，为什么只有一个能进入复核？

| 输入 | 工具观察 | 正确结果 |
|---|---|---|
| A17，10:05 | 普通订单已扣款，发放为空，A1 生效 | wait，10:15 后复查 |
| T30，10:20 | 已扣款，发放查询超时 | unknown，不建单 |
| X60，10:25 | 付款状态未知，即使发放为空 | payment_unknown，不检索规则，不请求审批 |
| A17，10:20 | 发放仍为空，超过宽限期 | review，等待人决定 |

规则来自第五篇的 A1。课堂使用固定观察日，10:00 扣款，`minute` 代表 10 点后经过的分钟。规则写的是“超过”，所以恰好 10:15 仍等待。预售 P40 采用 A2，不能套用上表。

### 还没查询，和已经查到未知，有什么差别？

假设已经确认订单可见。下面把付款这一关单独拿出来。前四个输入只改变付款事实，最后一个输入专门模拟发放先返回的情况。

```python
def payment_gate(facts):
    if "query_payment" not in facts:
        return "query_payment"
    status = facts["query_payment"]
    if status == "paid":
        return "continue"
    if status == "unpaid":
        return "unpaid"
    return "payment_unknown"

for facts in [
    {},
    {"query_payment": "paid"},
    {"query_payment": "unpaid"},
    {"query_payment": "unknown"},
    {"query_delivery": "empty", "query_payment": "unknown"},
]:
    print(payment_gate(facts))
```

```text
query_payment
continue
unpaid
payment_unknown
payment_unknown
```

第一行缺少字段，还需要查一次付款。最后两行已经查过却没有确证，继续查发放条款也补不齐付款证据。第二行的 `"continue"` 只是函数返回的字符串，表示可以接着核实发放和规则。

工程把这个判断分给 `agent/domain.py` 的两个函数。`choices` 在已有付款结果且不为 paid 时返回空候选，拒绝继续查规则。`verdict` 单独区分 unpaid 与 payment_unknown，再读取发放状态。只改前者，可能在结算时访问不存在的发放字段。只改后者，程序可能已经多查了规则。

在 Java 服务中可以把前者类比为确定可用操作的策略方法，后者类比为根据证据计算业务状态的领域方法。不要把授权和是否超期的判断藏进提示词。

## 如果先查了发放，结论会改变吗？

`test_unknown_payment` 把 X60 送进真实的 LangGraph 路由，输入身份是 Alice，观察时刻为 10:25。`delivery_first` 只影响支付和发放都可以选择时先查哪一侧。读取器记录每一次真正调用的工具，写入器用 `Mock` 统计调用次数。

| 测试参数 | 应发生的读取 | 应禁止的动作 |
|---|---|---|
| False | query_order → query_payment | 不再查发放或规则 |
| True | query_order → query_delivery → query_payment | 即使发放为空也不查规则 |

两条路径都停在 `payment_unknown`，没有审批中断，写入次数为零。第二行多读了发放，却没有多出可用于证明付款的证据。

::: details 配套工程 · 两种读取顺序的测试实现

这里列出 `tests/test_agent_practice.py` 里的相关导入和用例。`tmp_path` 是 pytest 分配的临时目录，`delivery_first` 则由参数化测试依次传入 False 和 True。

```python
from unittest.mock import Mock

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from agent.domain import baseline, execute
from agent.flow import build, config, initial
```

<<< @/../examples/tests/test_agent_practice.py#unknown [tests/test_agent_practice.py · 两种读序]

第二组回到 `plan` 时，已经拿到发放为空和付款未知两个观察。`choices` 给出空列表，执行转向 `assess`。若只检查状态，不检查 `reads`，就可能漏掉悄悄发生的额外检索。

:::

### 让正常订单走一次人工复核

[审批示例](./approval)用同一条流程对照已核实付款的 A17。A17 在 10:20 发放为空，保存中断后由人工同意。复核时若已经补发，结果应为 stale，写入调用为 0。仍为空才调用 writer 一次。这里用的是测试替身，下一步再检查真实工单行数。

## 审批时重启，怎样证明工单只写了一张？

`verify_agent.py` 使用两次 `TestClient` 生命周期。第一个应用关闭后，第二个应用只复用临时 SQLite 文件和任务号，不能依赖原有内存。两次都经过真实的 FastAPI 路由，没有打开网络端口。

1. 第一次启动按上表创建四笔任务，都返回 HTTP 201，但业务状态不同。T30、X60 都没有读 search_rules，提前批准得到 409。最后一笔 A17 的任务号用来在第二次启动时查询。
2. 第二次启动读取 A17。原身份读到 review，demo-b 读取同一任务得到 404。原身份连续批准两次，响应依次为 200 和 409。再次读取确认 ticketed。
3. 关闭应用后直接执行 `SELECT count(*) FROM tickets`。结果必须是 1。不能只从两次响应推断写入次数。

::: details 完整的两次启动与落库核对

<<< @/../examples/verify_agent.py [verify_agent.py]
:::

```text
A17 5 wait 仍在宽限期内，建议 10:15 后复查。
T30 20 unknown 发放查询超时，状态未知，保留请求编号稍后重查。
X60 25 payment_unknown 付款状态未知，核实前不能登记到账异常。
A17 20 review 已超过宽限期，未查到发放记录，等待人工确认。
200 ticketed
409 conflict
工单数 1
```

若重启后读不到任务，先检查两次 `make_app` 是否拿到了同一个 path，再检查线程号和课堂身份。若审批前 task 已变成 wait，检查 minute 是否恰好为 15。若次次都能批准，确认不是误把第二次批准写成重新创建任务。

::: details 恢复反例 · 批准后进程发生故障，如何判断要不要再点一次？
`tests/test_agent.py` 中的 `test_crash_after_commit` 在第一份图写入工单后抛出异常，保留 approved 快照。GET 应能读到“待核对”，重复批准返回 409。核对外部结果后，原线程用 `invoke(None, cfg)` 续跑，GET 变成 ticketed，工单仍为 1。详细过程见[服务封装](./service)。只验证正常重启无法覆盖这个故障窗口。
:::

## 浏览器里前后两个请求怎样关联？

第一段 JSON 发给 `POST /agent/tasks`，默认教学身份 demo-a。创建响应里的 `id` 是任务号。第二段 JSON 发给 `POST /agent/tasks/{task}/resume`，路径中的 `{task}` 就是刚才的任务号。A17 是订单号，同一订单可以有多次调查，不能拿它替代任务号。

```json
{"order":"A17","minute":20}
```

```json
{"decision":"approve"}
```

可选的浏览器入口是 PyCharm 运行 `main_agent.py` 后的[本机接口文档](http://127.0.0.1:8000/docs)。`GET /agent/tasks/{task}/trace` 会显示四组选择和读取与最终判定。换成 demo-b 查看 Alice 的同一任务，响应为 404。`main_agent.py` 在工程 data 目录保存 agent.sqlite3。`verify_agent.py` 的临时库与它互相独立，网页实验也不会连到这两个库。

## 按一条任务读源码

**第一站，工具与策略。** `query_order` 先查归属，`execute` 绑定服务端身份和订单。`choices` 只提供仍然需要的动作。`search_rules` 复用第五篇的可见性过滤和 BM25。只有事先核准的条款能参与判定。`verdict` 把规则与观察组合成业务状态。

::: details 展开工具、合成数据和固定流程
<<< @/../examples/agent/domain.py [agent/domain.py]
:::

**第二站，业务图。** plan 选择工具，observe 记录事实并返回 plan。没有可选动作时交给 assess。初查最多四次。只有 review 进入人工复核，同意后另做一次发放重查，仍为空才进入 ticket。写入前核对任务与订单绑定，再按同一任务号去重。

::: details 展开 LangGraph 完整实现
<<< @/../examples/agent/flow.py [agent/flow.py]
:::

**第三站，HTTP 和状态。** 创建时由服务分配线程号，读取时核对归属，重复恢复时检查当前状态。GET events 回放已提交的事件，实时推送对照见[流式输出](./stream)。

::: details 展开路由与启动入口
<<< @/../examples/agent/api.py [agent/api.py]

<<< @/../examples/main_agent.py [main_agent.py]
:::

## 让模型实际参与哪一步

| 入口 | 谁决定下一步 | 这次能验证什么 |
|---|---|---|
| `verify_agent.py` | 业务图按脚本从候选中取首项 | 真实 HTTP 路由、SQLite、审批与重启 |
| `tests/test_agent.py` 的 `test_choice` | SDK 客户端替身给一次选路回包 | A17 有两个候选时允许发放优先 |
| 同文件的 `test_native_observations` | 原生循环逐轮回放工具请求 | 下一轮能读到先前的观察，非法动作会被拒绝 |
| `agent_labs/a09_langchain.py` | LangChain 的 `create_agent` 执行固定消息序列 | 模型节点、工具节点和回包配对，详见[框架实验](./langchain) |
| `verify_mcp.py` | 图继续负责选路和审批，读取改走本地 MCP | 原八题的终态、事实和动作顺序，详见[MCP](../mcp/intro) |

X60 单独放在图和 HTTP 回归中。八题基准保持原样，不能把八题全过当成 MCP 已支持新的付款枚举。MCP 客户端有独立状态白名单，扩展时还需同步契约和客户端校验。

默认 HTTP 服务使用脚本选路，`mode` 返回 scripted。`try_agent.py` 单独比较模型选择，默认仍离线。固定问题是“普通订单 A17，核实扣款与到账情况”。第一次只有查订单，后面支付和发放均可读时才有选择空间。两者都查完，是否检索和是否允许建单仍由程序判定。

::: details 展开 try_agent.py · 单次选择与可选在线对照
<<< @/../examples/try_agent.py [try_agent.py]

```text
离线策略
['query_order', 'query_payment', 'query_delivery', 'search_rules']
wait A1
```

如需真实对照，**只在 try_agent.py 的 PyCharm 运行配置里**设置 `TUTORIAL_LIVE=1`、`OPENAI_API_KEY`、`OPENAI_MODEL`，选择支持 Responses 工具调用的模型。会向配置的模型端发送固定教学任务、工具说明和合成事实，可能计费。不要把密钥写入代码或截图。实验仅请求一次工具选择，允许支付和发放换序。未选合法动作则停止，网络或鉴权错误让实验报错。这里没有调用付费模型验证效果，测试使用了接口替身。

:::

## 离生产还有哪些距离

课堂身份可以随意切换，单进程锁会阻塞其他任务，模拟时钟不跟现实时间推进。默认演示数据固定，审批实验通过替身模拟发放变化。真实部署要接可信身份、核验写入时的业务版本、限制并发并管理任务版本。这个项目能证明本地恢复和防重行为，不能证明分布式环境下的可靠性。

::: details 为什么不用模型直接输出“是否创建工单”？
可让模型提供建议。但授权、是否超期、证据是否完整、是否重复写入都有可执行的业务约束，程序可以逐项验证。
:::

::: details 五分钟怎样演示这个项目？
先对照 A17 和 T30，再让 A17 在 10:20 暂停。重启后审批两次，展示记录条数。最后给出八题轨迹对比，并说明脚本模拟、真实运行和未验证边界。
:::

## 五种故障，各自最早在哪里出现？

正常重启只证明原任务能继续。下面每行只改变一个条件，分别查看权限、重查、写入或并发控制留下的记录。

| 想验证的风险 | 从哪里开始 | 验收信号 |
|---|---|---|
| 模型给出未完成调用 | [try_agent_failures.py](./debug) | 只有正常样本会执行选择 |
| 发放一直没有响应 | [try_agent_runtime.py](./limits) | 查询两次后终止，不能据此查超期条款 |
| 等待支付时用户取消 | 同一脚本的 cancel_in_flight | 工具已清理，没有启动发放查询 |
| 提交工单以后进程退出 | [test_crash_after_commit](./recovery) | 同线程续跑，数据库仍只有一行 |
| 两个审批同时到达 | [test_concurrent_resume](./idempotency) | 一次 200，一次 409，只有一次有效审批 |

## 一分钟的差别，能改变什么？

下面在同一服务中创建三笔互相独立的任务。每次创建后都提交同样的拒绝请求。最后两列分别是恢复请求的 HTTP 状态码和响应中的状态字段。

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from agent.api import make_app

with TemporaryDirectory() as folder, TestClient(make_app(Path(folder) / "cases.db")) as client:
    for code, minute in [("A17", 15), ("A17", 16), ("P40", 20)]:
        task = client.post("/agent/tasks", json={"order": code, "minute": minute}).json()
        path = "/agent/tasks/" + task["id"] + "/resume"
        response = client.post(path, json={"decision": "reject"})
        print(code, minute, task["evidence"]["search_rules"]["id"],
              task["status"], response.status_code, response.json().get("status"))
```

```text
A17 15 A1 wait 409 None
A17 16 A1 review 200 rejected
P40 20 A2 presale 409 None
```

A17 的两次查询都找到 A1。10:15 正好在边界，10:16 才超过宽限期，分歧出现在 `decision`。只有第二行停在审批节点，因此只有它接受拒绝决定。P40 是预售，依据 A2。第一和第三行的 409 响应没有 `status` 字段，`.get("status")` 才显示 `None`，创建时的业务状态依然有效。

[代码与 Dify 的对照](./dify)还会比较两个实现在哪一层绑定订单、记录授权与幂等。下一篇会把查询从进程内函数换成 [MCP 服务](../mcp/intro)。

**测试、评测与综合实战** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [工作流与 Agent](https://docs.langchain.com/oss/python/langgraph/workflows-agents) · [中断与恢复](https://docs.langchain.com/oss/python/langgraph/interrupts) · [OpenAI 工具调用](https://developers.openai.com/api/docs/guides/function-calling/) · [Agent 测试](https://docs.langchain.com/oss/python/langchain/test)
