# 从固定排查流程演进到 Agent

面对“我怎么还没到账”和“账户是不是扣了两次”这两个问题，你会先查哪张表？

第一位同事最关心业务结果，第二位更关心账户扣减。两次都需要核对两边的记录，但可以先查最相关的一侧。我们用这个很小的选择，测量引入动态决策需要付出的代价。

## 用户连订单号都没给，先查什么

“这条规则让等多久”和“我的订单要等多久”只差几个字，取数范围却完全不同。第一句若已选定 R02，就能从当天生效的条款找到答案。第二句缺订单号，连扣减发生的时刻都不清楚。

| 入口收到的字段 | 第一步 | 可以说到哪一步 |
|---|---|---|
| 只有 `rule_code="R02"` | 查规则，不读流水 | 3 月 1 日的条款规定从扣减起等 15 分钟，不知道哪笔单何时到期 |
| 只有“到账了吗” | 追问订单号 | 不能随手取最近一笔 |
| R02 和 REC-017 都有 | 按订单进入调查 | 先看证据，不能拿提问者选的条款直接判单 |

下面的 `ask` 是路径对比用的 Python 入口。参数由调用方明确传入，没有让模型猜意图。工作台的订单调查接口仍要求填写订单号。`by_code` 在当前租户和日期内选版本，如果未查到有效规则也会请求补充信息。无订单的两条分支不创建调查任务。

<<< @/../examples/reconcile/agent.py#ask

## 一句话里提到另一笔，先把旧证据拿掉

`Selection` 表示当前屏幕选中的订单、任务和证据。`orders` 表示明确选中的编号，`same` 表示点了“沿用这笔”。传空元组就是尚未选定，跟“沿用这笔”含义相反。这是一个可单独运行的表单适配示例，问题文字只用来表明查询重点。

<<< @/../examples/reconcile/intake.py#decide [reconcile/intake.py · 只读入口]

为什么返回两个值？第一个让界面知道下一轮可以沿用谁，第二个回答这一轮。查无可见记录时，也要把第一个值清空。否则输入一个无权查看的编号之后，界面还会展示上一笔单的流水。

<<< @/../examples/verify_reconcile_cases.py#correction [verify_reconcile_cases.py · 三次输入]

`assert` 在这里把预期写进回放。下面按返回顺序把三个结果展开，任务编号用甲、乙代替。

```text [三轮之后的状态]
019 → 甲   duplicate  TX-019-A、TX-019-B、BZ-019   WAITING_REVIEW
空  → 无   clarify    无证据                       未创建任务
022 → 乙   matched    TX-022、BZ-022               DONE
回看甲                仍在 WAITING_REVIEW          note 为空
```

离开页面时把甲从当前选择移除，保留历史任务。此处只处理串行输入。网页若允许并发请求，还要给每次选择附序号，迟到的甲不能覆盖乙的屏幕。遇到需要审批写入的业务，提交时还需核对目标版本，单靠前端隐藏按钮没有这个保证。

## 先把三种方案写在同一张表里

输入固定为 REC-017、10:05、“何时到账”。当时只有账户流水 TX-10086，业务查询成功返回空列表。适用规则 R02-v1 允许等待到 10:15。

| 调查模式 | 第一项 | 第二项 | 是否查条款 | 离线结果 |
|---|---|---|---|---|
| `rules` | 账户 | 业务 | 否，程序内已有阈值 | 等到 10:15 |
| `workflow` | 账户 | 业务 | 是，必须核对有效版本 | 等到 10:15，附规则 |
| `agent` | 业务 | 账户 | 是，必须核对有效版本 | 等到 10:15，附规则 |

这里的 `rules` 指规则基线，工具轨迹里的同名 `rules` 指一次知识库查询。基线也会从受信任的配置获得当天的宽限期，区别在于它不走文本检索和模型路径。

三种方案共享相同事实与确定性判定。在线模式下固定工作流只在整理报告时需要模型，Agent 还可以调用一次模型选择第一项查询。纯规则模式始终使用本地模板。

## 把“可以决定的事”缩到一个函数

有了可见订单，计划节点每次只看已取得的观察。下面是从空字典到核对的全过程。

```text [离线 Agent 路径]
已有观察 {}                         可选 account、business
问题包含“到账”                     先选 business
已有观察 {"business": []}           只剩 account
已有观察 {"business": [], ...}      两侧都查过，进入 compare
```

业务查询成功但没有结果，`business` 对应 `[]`。查询未能获得可信响应时，对应 `None`。尚未查询时，字典中没有这个键。三者不能用 `if not observations.get("business")` 来判断，空列表和未知都会被误认为“没查过”，循环就可能重放同一次查询。

`route` 会在两个时刻被调用。核对前还没有 `facts`，读下面的 `remaining` 那一段即可。核对后已经有了 `facts`，才会走开头的分支。

<<< @/../examples/reconcile/agent.py#route

`remaining` 每轮重新计算，防止重复查询。`tools` 记录已经实际执行的动作，达到两次流水读取上限时还有缺失，就说明状态不一致，立即停止。两个动作都完成后返回 `compare`，不再询问模型。

## 为什么回放同一种问题，会走两条路径

假设两次都问“回放到账”。两笔单当前已经对齐。REC-022 的业务流水 09:31 发生，09:31 可见。REC-017 的业务流水 10:01 发生，10:12 才可见。后者尤其容易被误读成“10:05 就能看见”。

固定流程对这两次回放都补查 R08。动态分支遍历业务观察，`any(...)` 在遇到一条晚到记录时就返回真，只为 REC-017 补查。比较字符串成立的前提是这里的时刻同日且固定写成两位小时和分钟。跨日的办法见[带日期的时间契约](./java)。

<<< @/../examples/reconcile/agent.py#followup

`visibility` 是在本地读一条解释可见时间的规则。主条款仍是 R01，补充条款 R08 单独列出。应当补查却没有取到条款时，图把报告交给人工。是否补查由已知数据和代码决定。模型能参与的选择更窄。

## 模型如何选择第一侧

下一段代码来自 `reconcile/gateway.py`。离线时用问题中是否包含“到账”作为课堂策略。在线时 `Selection` 只允许 `account` 和 `business`，也不接受新的订单号、地址或租户。最终执行函数仍由本地程序映射。

<<< @/../examples/reconcile/gateway.py#choose

如果只剩一个选项，直接返回，节约一次模型调用。当模型提出不在本轮许可范围内的动作，先使用本地策略，并由外层 `route` 再次核对。`fault` 注入演练优先走离线路径，避免一次测试意外发出模型请求。

这段循环借用了 ReAct 中“基于已有观察选择下一步”的思想。它保存动作与结果，不保存模型内部推理。这个项目有意保留一个很小的决策空间。模型不能决定是否跳过核对，也不能自行写入复核意见。

## 同一笔单的三行结果

这段完整示例在临时库加载合成流水。`tools` 是各节点记录的逻辑动作。订单调查还会在入口读取本地快照检查可见性，不能把动作数直接当作 SQL 次数。

```python [exercise_17.py]
from pathlib import Path
from tempfile import TemporaryDirectory

from reconcile import agent, ledger

with TemporaryDirectory() as folder:
    db = Path(folder) / "routes.db"
    ledger.seed(db)
    for mode in ("rules", "workflow", "agent"):
        row = agent.investigate(db, "REC-017", mode=mode, question="何时到账")
        print(mode, row["tools"], row["rule"] or "-", row["status"])
```

```text [离线输出]
rules ['account', 'business'] - wait
workflow ['account', 'business', 'rules'] R02-v1 wait
agent ['business', 'account', 'rules'] R02-v1 wait
```

如果关注扣减，离线选择器先查 `account`。对于当前租户不可见的 REC-099，三种模式的动作列表都为空。入口已检查可见性，不会把订单交给模型。

## 动态分支省下了什么

上面三行都读了两侧，换一个先后顺序没有减少读取。另一组回放里，动态分支对准时到账的单省了一次条款查询。是否值得为此增加选路、校验和维护成本，要连同漏查的代价一起看。[第 26 章](./compare)列出了逐组结果。

::: details 业务查询超时后可以重新规划并无限重试吗？
超时是一次已经发生的观察。图会记录 `business=None`，继续补齐账户事实，然后走 `unknown` 和复核。短重试即使需要，也要限制在适配器的预算内，并验证重试不会让总时限失控。
:::

::: details 选择器重复返回 business，会发生什么

假定业务侧已经成功查空，下面的选择器仍然提交 `business`。此时唯一合法的动作是 `account`。

```python
from reconcile.agent import route

class Broken:
    def choose(self, allowed, question):
        return "business"

state = {
    "observations": {"business": []},
    "tools": ["business"],
    "mode": "agent",
    "question": "何时到账",
}
try:
    route(state, Broken())
except ValueError as exc:
    print(exc)
else:
    raise AssertionError("重复动作被放行")
```

```text
禁止执行未授权或重复的动作
```

选择器即使产生了错误动作，校验也会在调用下游之前拒绝它。正常选择器只剩一个选项时会直接取出 `account`。
:::

下一步 · [让同一项只读查询也能被 MCP 客户端使用](./tools)

**构建能够自主调查的 Agent · 17 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
