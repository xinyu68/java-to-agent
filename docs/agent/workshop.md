# 实战 · 企业业务异常排查助手

你要给客服交付一个排查服务。用户说“钱已经扣了”，但付款接口暂时无法确认。发放记录为空，宽限期似乎也过了。此时能申请异常工单吗？

本章分三次交付。先写业务判定，再把策略接入图并验证审批边界，最后用 HTTP 和重启实验核对持久化结果。每一步都先留出自己实现的接口，再给工程答案。用 PyCharm 打开[配套工程](/workshop.zip)中的 `document-workshop` 根目录，按[实验环境](../reference#agent)准备 Python 3.12。所有订单都是合成数据，练习使用本机临时库，不需要模型账号。

## 交付一 · 不接模型，先把业务判断写对

| 输入 | 工具观察 | 正确结果 |
|---|---|---|
| A17，10:05 | 普通订单已扣款，发放为空，A1 生效 | wait，10:15 后复查 |
| T30，10:20 | 已扣款，发放查询超时 | unknown，不建单 |
| X60，10:25 | 付款状态未知，即使发放为空 | payment_unknown，不检索规则，不请求审批 |
| A17，10:20 | 发放仍为空，超过宽限期 | review，等待人决定 |

规则来自第五篇的 A1。课堂使用固定观察日，10:00 扣款，`minute` 代表 10 点后经过的分钟。规则写的是“超过”，所以恰好 10:15 仍等待。预售 P40 采用 A2，不能套用上表。

### 在空文件中完成付款判断

在项目根目录新建 `practice_gate.py`。先假设订单已经确认可见，付款查询可能尚未发生、已付、未付或结果未知。请补全函数，让四行断言全部通过。最后一组刻意让发放查询先完成，别假定字典里的插入顺序。

```python [practice_gate.py · 先自己实现]
def payment_gate(facts):
    raise NotImplementedError

assert payment_gate({}) == "query_payment"
assert payment_gate({"query_payment": "paid"}) == "continue"
assert payment_gate({"query_payment": "unpaid"}) == "unpaid"
assert payment_gate({"query_delivery": "empty", "query_payment": "unknown"}) == "payment_unknown"
```

::: details 对照实现 · 缺少字段与查到未知的区别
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
```

缺字段表示还要获取证据，得到 unknown 表示已经尝试但无法确认。把所有“不是 unpaid”的值都放行，会让 X60 继承普通订单的超期规则。新状态也应保守处理。`continue` 是练习里的信号，表示通过付款这一关，仍需看发放与规则。
:::

工程把这个判断分给 `agent/domain.py` 的两个函数。`choices` 在已有付款结果且不为 paid 时返回空候选，拒绝继续查规则。`verdict` 单独区分 unpaid 与 payment_unknown，再读取发放状态。只改前者，可能在结算时访问不存在的发放字段。只改后者，程序可能已经多查了规则。

在 Java 服务中可以把前者类比为确定可用操作的策略方法，后者类比为根据证据计算业务状态的领域方法。不要把授权和是否超期的判断藏进提示词。

## 交付二 · 用两种读取顺序验证同一个结论

在项目根目录新建 `test_practice_order.py`，写一个图的集成测试。让图继续执行真实的候选检查与判定，只替换选择器、读取器和写入器。测试从 `initial("x60", "alice", "X60", 25)` 开始。第一遍优先查付款，第二遍优先查发放。先写出以下两个函数。

```python [待实现接口 · 放在测试函数里]
def choose(allowed, facts):
    # 由测试参数 delivery_first 决定选第一个还是最后一个候选
    raise NotImplementedError

def observe(s):
    # 把动作追加到 reads，调用 execute，返回合并后的 facts
    raise NotImplementedError
```

用 `Mock()` 代替 writer。把它们传给 `build(InMemorySaver(), tmp_path / "case.db", choose, writer, observer=observe)`。读数要在调用工具的位置记录，避免只看结尾的 facts。

| 测试参数 | 应发生的读取 | 应禁止的动作 |
|---|---|---|
| False | query_order → query_payment | 不再查发放或规则 |
| True | query_order → query_delivery → query_payment | 即使发放为空也不查规则 |

两个测试都要断言 `status == "payment_unknown"`、没有待处理的中断、writer 从未调用。若时间不方便，直接在下方代码中追一次 allowed 和 reads 的变化。

::: details 对照完整 pytest 用例
在 `tests/test_agent_practice.py` 右键运行 `test_unknown_payment`。自己新建测试文件时，先补上这几行导入。

```python
from unittest.mock import Mock

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from agent.domain import baseline, execute
from agent.flow import build, config, initial
```

<<< @/../examples/tests/test_agent_practice.py#unknown [tests/test_agent_practice.py · 两种读序]

在 `observe` 里给 `name = s["action"]` 打断点。第二组在付款前已持有 empty。回到 plan 时，`choices` 发现付款未知，应直接交给 assess。只要断点再出现 search_rules，这一版就不能通过。
:::

### 让正常订单走一次人工复核

把 X60 的反例留在测试里，再单独运行 `agent_labs/a18_approval.py`。A17 在 10:20 发放为空，保存中断后由人工同意。复核时若已经补发，结果应为 stale，写入调用为 0。仍为空才调用 writer 一次。这里用的是测试替身，下一步再检查真实工单行数。

## 交付三 · 用 HTTP 跨两次启动验收

在自己的文件里实现 `def verify(): ...`。用 `TemporaryDirectory` 分配临时目录，在里面建立 `case.db` 路径。使用两段 `with TestClient(make_app(path)) as client`，中间关闭第一次应用，第二次只复用文件路径和任务号。

1. 第一次启动按上表创建四笔任务。每次断言 HTTP 201 和明确的业务状态。T30、X60 不能有 search_rules，尝试批准应为 409。保存最后一笔 A17 的任务号。
2. 第二次启动读取 A17。原身份读到 review，demo-b 读取同一任务得到 404。原身份连续批准两次，响应依次为 200 和 409。再次读取确认 ticketed。
3. 关闭应用后直接执行 `SELECT count(*) FROM tickets`。结果必须是 1。不能只从两次响应推断写入次数。

::: details 对照完整实现 · 右键运行 verify_agent.py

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
运行 `tests/test_agent.py` 中的 `test_crash_after_commit`。第一份图写入工单后抛出异常，保留 approved 快照。GET 应能读到“待核对”，重复批准返回 409。核对外部结果后，原线程用 `invoke(None, cfg)` 续跑，GET 变成 ticketed，工单仍为 1。详细断点见[服务封装](./service)。只验证正常重启无法覆盖这个故障窗口。
:::

## 在浏览器中手动走一遍

1. 在 PyCharm 运行 `main_agent.py`，保持窗口开启。若 8000 端口被前几篇示例占用，先停掉对应的实验服务。打开 [本机交互文档](http://127.0.0.1:8000/docs)。
2. 展开 POST `/agent/tasks`，选择 Try it out，填入下方请求体，保留默认课堂身份 demo-a。点击 Execute，复制返回 JSON 里的 id。
3. 在 GET `/agent/tasks/{task}/trace` 填入 id，查看四组选择和读取及最后的判定。把 X-Demo-Key 换成 demo-b 再读，预期为 404。
4. 停止程序再运行同一个文件。用 demo-a 查看原任务，应该仍是 review。将第二份请求体交给 POST `/agent/tasks/{task}/resume`。首次同意返回 200，重复提交返回 409。

```json
{"order":"A17","minute":20}
```

```json
{"decision":"approve"}
```

`main_agent.py` 在工程 data 目录保存 agent.sqlite3。`verify_agent.py` 的临时库与它互相独立，网页实验也不会连到这两个库。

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

默认 HTTP 服务使用脚本选路，`mode` 返回 scripted。要单独比较模型选择，右键运行 `try_agent.py`，默认仍离线。固定问题是“普通订单 A17，核实扣款与到账情况”。第一次只有查订单，后面支付和发放均可读时才有选择空间。两者都查完，是否检索和是否允许建单仍由程序判定。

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

::: details 自测 · 为什么不用模型直接输出“是否创建工单”？
可让模型提供建议。但授权、是否超期、证据是否完整、是否重复写入都有可执行的业务约束，程序可以逐项验证。
:::

::: details 面试追问 · 五分钟怎样演示这个项目？
先对照 A17 和 T30，再让 A17 在 10:20 暂停。重启后审批两次，展示记录条数。最后给出八题轨迹对比，并说明脚本模拟、真实运行和未验证边界。
:::

## 用五种故障验收这条业务链

先运行 `verify_agent.py`，确认可以重启后审批。然后在 PyCharm 搜索下面的文件名，分别运行对应入口或测试。每次只改一个条件，遇到错误先看最早的异常事件。

| 想验证的风险 | 从哪里开始 | 验收信号 |
|---|---|---|
| 模型给出未完成调用 | [try_agent_failures.py](./debug) | 只有正常样本会执行选择 |
| 发放一直没有响应 | [try_agent_runtime.py](./limits) | 查询两次后终止，不能据此查超期条款 |
| 等待支付时用户取消 | 同一脚本的 cancel_in_flight | 工具已清理，没有启动发放查询 |
| 提交工单以后进程退出 | [test_crash_after_commit](./recovery) | 同线程续跑，数据库仍只有一行 |
| 两个审批同时到达 | [test_concurrent_resume](./idempotency) | 一次 200，一次 409，只有一次有效审批 |

**做一个独立改造。** 把课堂时钟从 10:20 改为 10:15，重复同一个问题，再改到 10:16。保存这两次轨迹，圈出第一个不同的事件。预期工具顺序和 A1 依据不变，分歧发生在 decision。前者是 wait，后者是 review。不要为了改变结果而修改查询工具。

试过[代码与 Dify 的对照](./dify)后，还可以比较两个实现在哪一层绑定订单、记录授权与幂等。下一篇会把查询从进程内函数换成 [MCP 服务](../mcp/intro)。

## 自己动手

在 PyCharm 中运行 `verify_agent.py`。把最后一笔 A17 暂时改成 P40 和 20 分钟，保留原预期 review。先预测会在哪条断言停下，再把它独立写成预售回归测试。

::: details 展开参考解法与验收结果
预售应返回 presale，证据为 A2，因此原来的 review 断言会失败。保留原审批用例，另建请求断言 `task["evidence"]["search_rules"]["id"] == "A2"`。再试恢复，预期 409。
:::

**测试、评测与综合实战** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [工作流与 Agent](https://docs.langchain.com/oss/python/langgraph/workflows-agents) · [中断与恢复](https://docs.langchain.com/oss/python/langgraph/interrupts) · [OpenAI 工具调用](https://developers.openai.com/api/docs/guides/function-calling/) · [Agent 测试](https://docs.langchain.com/oss/python/langchain/test)
