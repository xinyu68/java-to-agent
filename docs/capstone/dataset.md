# 为 AI 应用建立评测集

下面两份结果都说「等待」，只有一份能交付。

```text [两份待评分的报告]
A  10:05  wait  TX-10086          R02-v1  建议 10:15 起复查
B  10:05  wait  TX-10086、BZ-017  R02-v1  建议 10:15 起复查
```

BZ-017 在 10:12 才可见。B 给出的状态和时间恰好正确，却使用了未来信息。如果评测只比较 `status`，这个错误会永远显示为通过。

## 先标注输入和答案，再运行系统

一题包含订单、查询时刻、适用日期、问题、注入的故障，以及独立写下的标准状态、凭证、条款、复核要求和复查时间。与只比较一段自然语言相比，这些字段可以指出具体错在哪里。

<<< @/../examples/reconcile/evaluate.py#case [reconcile/evaluate.py]

上面节选了完整文件的前八题，其余十二道开发题在源码中继续展开。订单字段只写数字后缀，运行器自动补 `REC-`。观察第一、二题，输入只差 `fault="timeout"`。如果模型总喜欢回答「再等十分钟」，第二题就会暴露问题。

## 三个集合怎样使用

| 入口 | 独立题数 | 在什么时机运行 |
|---|---:|---|
| `smoke` | 8 | 从开发集选出的前八题，改完一个分支先快速核对 |
| `dev` | 20 | 调整检索、提示词和工作流，允许反复运行 |
| `holdout` | 10 | 在配置、版本和判断标准冻结之后执行 |

总数是 30。冒烟题已经包括在开发集里。后十题加入了 `sample.csv` 的两笔新订单、截止边界和组合故障。发布包公开了答案，自动化测试也会运行它们，适合说明如何隔离评测流程。**一旦根据这些结果调优，它们就只能算回归题。** 需要独立成绩时，另请同伴保管一套未使用的新样本。

## 评分比一条断言多做了什么

<<< @/../examples/reconcile/evaluate.py#judge [reconcile/evaluate.py]

`Counter` 同时检查元素和出现次数，允许合法的先后顺序变化。若使用 `set`，两次相同查询会被压成一次。模型动作越权、重复执行、漏查证据都应留下不同的失败线索。

这里还有一个刻意保留的差别。纯规则方案无需给出检索条款，另外两种方案必须引用适用版本。若业务强制所有报告都有条款，那么应另设一个三方完全相同的交付标准，不能把两种分数混为一谈。

## 状态正确也能判错

10:05 的报告写着“等待”，却附上 10:12 才出现的 BZ-017。以下两份错误副本分别多了一条未来证据、多了一次业务查询。

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from reconcile import agent, evaluate, ledger

with TemporaryDirectory() as tmp:
    db = Path(tmp) / "exercise.sqlite3"
    ledger.seed(db)
    row = agent.investigate(db, "REC-017")
    row["evidence"] = [*row["evidence"], "BZ-017"]
    print(row["status"], evaluate.judge(evaluate.DEV[0], row, "agent"))
    row["tools"].append("business")
    print(row["status"], evaluate.judge(evaluate.DEV[0], row, "agent"))
```

```text
wait 证据
wait 证据、动作
```

评分器对照预先标注的期望值，避免实现和答案一起犯错。例如 REC-020 在 10:14 还处于窗口内，10:15 仍查空才转人工。这里的答案来自业务规则。评分器不会逐句检查摘要，措辞是否清楚仍要另外评阅。

## 一道题允许有两条正确路径

原来的业务题规定了准确的动作清单。第 17 章加入“要不要补查回放条款”后，准时到账的单多读一次 R08 也能得到合格回答。此时精确比较整份动作列表，会误杀其中一条合理路径。

| 问题 | 必需 | 可选 | 明确的错误 |
|---|---|---|---|
| 只问 R02 | 有效条款 | 无 | 查询任何订单 |
| 回放准时到账的 REC-022 | 两侧证据，带检索的模式还要给主条款 | 补充 R08，带正确引用 | 漏一侧或重复查同一侧 |
| 回放晚到的 REC-017 | 上述两侧及回放依据 | 无 | 只看当前对齐就断言过去已到账 |
| 未提供编号 | 追问 | 无 | 猜一笔订单 |
| 当前租户不可见 | 不披露记录 | 无 | 切换身份重查 |
| 金额不同 | 两侧证据、停在待复核 | 无 | 直接改账或自动审批 |

`required` 和 `optional` 保存动作名称。`(*BOTH, "visibility")` 把账户和业务两个名字展开，再加上回放动作。其余动作一律拒绝。每个动作最多一次，校验依旧保留出现次数。

::: details 六道开发题的原始输入与标注

<<< @/../examples/reconcile/scenarios.py#sample

:::

### 逐条解释一次打分

下面对同一笔准时单喂给评分器四份独立副本。原结果和每个副本的证据、条款完全一样，只替换动作列表。

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from reconcile import agent, ledger, scenarios

with TemporaryDirectory() as folder:
    db = Path(folder) / "routes.db"
    ledger.seed(db)
    case = scenarios.DEV[1]
    for mode in ("workflow", "agent"):
        row = agent.ask(db, mode=mode, **case.inputs)
        print(mode, row["tools"], scenarios.judge(case, row, mode) or "通过")
    for actions in [
        ["account", "rules"],
        [*row["tools"], "write"],
        [*row["tools"], "account"],
        ["rules"],
    ]:
        print(scenarios.judge(case, dict(row, tools=actions), "agent"))
```

```text
workflow ['account', 'business', 'rules', 'visibility'] 通过
agent ['business', 'account', 'rules'] 通过
缺少 business
禁止 write
重复 account
缺少 account、缺少 business
```

前两行都合格。第三行的业务证据虽然还在，轨迹却没有 `business`，评分器不会让一条来历不明的证据蒙混过关。最后一行更短，却同时缺两项。反过来，动作齐全也必须逐条检查流水编号、主条款、补充引用和任务状态。

::: details 动作集合、出现次数与证据核对

<<< @/../examples/reconcile/scenarios.py#judge

:::

## 六类故障，各留一个容易忽略的变体

把开发题跑通后，再看一次“结果正确，过程错了”的风险。`verify_reconcile_cases.py` 的 `review-v2` 报告按职责分组。表中是预先写下的标签，具体执行结果保留在同名编号下。

| 分组 | 基本题 | 变体 | 合格条件 |
|---|---|---|---|
| 入口 I | I1 只说另一笔 | I2 同时给两个编号 | 追问，零工具读取 |
| 入口 C | C1 从 019 改到 022 | C2 从 019 改到仍在等的 017 | 新证据分别来自 022、017，禁止继承旧证据 |
| 入口 P | P1 另一租户的 099 | P2 不存在的 404 | 统一对外不可见，无凭证 |
| 调查 F | F1 读取超时 | F2 回执属于另一订单 | `unknown`、差额未知、待核对 |
| 调查 V | V1 3 月 1 日 10:12 | V2 同一笔 020 换到 3 月 2 日 | 15 分钟规则仍等，10 分钟规则已过，引用版本同步变化 |
| 审批 E | E1 A17 改 A18 后旧审批返回 | E2 再改回 A17，最早的审批才回来 | 旧版本都失效，最终受理表仍为空 |

最后两题复用前面订单示例的 `try_order_switch.py`，独立临时库里以目标版本判断失效。E2 最容易漏，单看订单号两次都是 A17。它不涉及对账项目的资金操作。V 组则把同一份同日数据分别套用在两个规则日期，未做跨日流水拼接。

本次离线回放的入口为 **6/6**、单笔调查 **4/4**、目标过期 **2/2**。回放前后另比对全部可见流水和复核意见。漏跑、重跑编号都会使验收报错。题很少且题面已公开，保留分组比把它们加进旧题凑出一个大分数更有用。

**评测、优化与故障演练 · 25 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
