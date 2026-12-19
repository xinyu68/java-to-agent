# 从固定排查流程演进到 Agent

面对“我怎么还没到账”和“账户是不是扣了两次”这两个问题，你会先查哪张表？

第一位同事最关心业务结果，第二位更关心账户扣减。两次都需要核对两边的记录，但可以先查最相关的一侧。我们用这个很小的选择，测量引入动态决策需要付出的代价。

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

先写状态变化，想清楚什么时候应该停止询问模型。

```text [离线 Agent 路径]
已有观察 {}                         可选 account、business
问题包含“到账”                     先选 business
已有观察 {"business": []}           只剩 account
已有观察 {"business": [], ...}      两侧都查过，进入 compare
```

业务查询成功但没有结果，`business` 对应 `[]`。查询未能获得可信响应时，对应 `None`。尚未查询时，字典中没有这个键。三者不能用 `if not observations.get("business")` 来判断，空列表和未知都会被误认为“没查过”，循环就可能重放同一次查询。

`reconcile/agent.py` 只根据键是否存在决定剩余动作。

<<< @/../examples/reconcile/agent.py#route

`remaining` 每轮重新计算，防止重复查询。`tools` 记录已经实际执行的动作，达到两次流水读取上限时还有缺失，就说明状态不一致，立即停止。两个动作都完成后返回 `compare`，不再询问模型。

## 模型看到的是可选动作，不是任意函数入口

下一段代码来自 `reconcile/gateway.py`。离线时用问题中是否包含“到账”作为课堂策略。在线时 `Selection` 只允许 `account` 和 `business`，也不接受新的订单号、地址或租户。最终执行函数仍由本地程序映射。

<<< @/../examples/reconcile/gateway.py#choose

如果只剩一个选项，直接返回，节约一次模型调用。当模型提出不在本轮许可范围内的动作，先使用本地策略，并由外层 `route` 再次核对。`fault` 注入演练优先走离线路径，避免一次测试意外发出模型请求。

这段循环借用了 ReAct 中“基于已有观察选择下一步”的思想。它保存动作与结果，不保存模型内部推理。这个项目有意保留一个很小的决策空间。模型不能决定是否跳过核对，也不能自行写入复核意见。

## 在 PyCharm 跑一组公平的对照

在配套工程根目录新建以下脚本。先预测三行输出，尤其注意工具列表和引用编号。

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

把问题改成“为什么重复扣减”，观察 Agent 的第一项也变成了 `account`。再将订单改成 `REC-099`。当前租户看不到这笔订单，三条轨迹都应为空。授权检查优先于模型选择，不能为了预测下一步先把不可见订单发给模型。

## 如何判断这次设计值不值得

这里的动态排序不减少必须执行的两次读取，页面也要等调查结束才能展示完整报告。假如实测任务通过率与固定流程相同，模型调用成本却更高，采用固定工作流十分合理。只有当业务允许提前结束某些分支，或者存在多种可选证据来源时，进一步引入规划能力才可能节省工作量。具体收益留给[三种方案评测](./compare)验证。

::: details 自测 · 业务查询超时后可以重新规划并无限重试吗？
超时是一次已经发生的观察。图会记录 `business=None`，继续补齐账户事实，然后走 `unknown` 和复核。短重试即使需要，也要限制在适配器的预算内，并验证重试不会让总时限失控。
:::

::: details 动手题与参考解法 · 构造一次重复选路
在 PyCharm 用下面这段最小代码替换正常选择器。已查过业务侧时，错误策略仍想再查一次。运行应触发路由拒绝，不能真正调用下游。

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

将返回值改为 `allowed[0]` 并打印 `route` 的结果，预期得到 `account`。这项测试直接验证执行边界，无需真实模型参与。
:::

下一步 · [让同一项只读查询也能被 MCP 客户端使用](./tools)

**构建能够自主调查的 Agent · 17 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
