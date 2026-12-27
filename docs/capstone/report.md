# 实现结构化异常分析报告

同一笔 REC-018，运营人员问“到底差了多少钱”，复核人员问“先给我看证据”。两个人需要的重点不同，底层事实相同。

| 证据编号 | 来源 | 金额 |
|---|---|---:|
| TX-018 | 账户侧 | 10 000 分 |
| BZ-018 | 业务侧 | 9 000 分 |

查账程序已经得到 `amount`，差额按“账户减业务”计算为 1 000 分，适用规则 `R03-v1`。模型的任务是理解用户关注点、整理证据并安排展示顺序。如何保证改变表达时，原来的差额不会被改写？

## 把内部报告和最终文字分开

先看一份合格的报告草稿。课堂默认的策略遇到“证据”二字就优先展示证据。在线模型可以根据完整问题判断用户意图，但必须返回同一套字段。

```json [REC-018 的一种合格草稿]
{
  "status": "amount",
  "evidence": ["TX-018", "BZ-018"],
  "rule": "R03-v1",
  "focus": "amount",
  "layout": ["evidence", "decision", "next"]
}
```

- `status` 复述已知状态，便于与账务程序的输出逐项比对。
- `evidence` 保存流水编号，`rule` 单独保存引用的规则版本。一个规则可能适用多笔流水，分开保存可以分别评测。
- `focus` 限定为金额、时间或原因。用户询问“这笔最终多扣了几分”时，模型可以识别这是一类金额问题。
- `layout` 给出三段的顺序。排查结论、证据和下一步都必须出现，顺序由本次问题决定。

实际返回给页面的 `summary` 由程序把各节拼接出来。流水金额、建议时间和允许的结论都来自已经验证过的本地数据。这种设计牺牲了一些文风自由度，换来可以逐项检查的输出。

## 看懂 Pydantic 的类型约束

`reconcile/gateway.py` 定义了两套结构。一套给选工具的步骤，另一套给生成报告的步骤。

<<< @/../examples/reconcile/gateway.py#schema

`Literal` 约束有限集合，类似 Java 枚举。`strict=True` 减少自动类型转换，`extra="forbid"` 让未知字段直接报错。例如服务端不接受草稿中的 `refund_now` 指令，无论它的值是 `true` 还是 `false`。

`list[Literal[...]]` 只约束列表里的每个元素。“next 出现两次、decision 缺席”仍可能通过类型检查。另一个容易误解的点是 `status: str` 可以接受拼写错误，下一层会将它和已知状态一字不差地比对。

## 先做一份可信模板，再尝试模型优化

下面是 `Gateway.compose` 的完整处理过程。`context` 把输入裁成上一章列出的四个字段，`LAYOUT` 的默认值是结论、证据、建议。

<<< @/../examples/reconcile/gateway.py#compose

`safe` 只读取本地已验证的内容。离线时它直接充当草稿。开启在线模式且没有注入故障时，`request` 将 `Draft` 作为 `response_format` 交给 SDK。接口拒答或草稿与事实冲突时，保留安全模板并记录 `fallback`。若走模型选路时已经失败，报告节点会跳过第二次在线调用。

这种做法还有一个好处。调试时可以把草稿单独打印出来，分清错误发生在意图选择、事实校验还是文字拼接。

## 两个问题，两个展示顺序

下面只用配套的 `Gateway` 和 `render`。同一份 `facts` 连续传入两次，只更换问题。

```python [exercise_15.py]
from reconcile.gateway import Gateway, render

facts = {
    "status": "amount",
    "proof": ["TX-018", "BZ-018"],
    "retry_at": None,
    "review": True,
    "diff_cents": 1000,
    "at": "10:05",
}
rule = {"id": "R03-v1", "text": "列出差额，交人工核查。"}
for question in ("到底差了多少", "先给证据，我想确认金额"):
    draft = Gateway().compose(question, facts, rule)
    summary, action = render(draft, facts)
    print(draft.layout)
    print(summary)
```

```text [离线输出]
['decision', 'evidence', 'next']
两侧金额不一致。账户减业务为 1000 分。依据 TX-018、BZ-018、R03-v1。请人工复核。
['evidence', 'decision', 'next']
依据 TX-018、BZ-018、R03-v1。两侧金额不一致。账户减业务为 1000 分。请人工复核。
```

两次都使用 1 000 分。即使用户只问时间，`amount` 状态也要求显示差额。前端如果还要把差额做成可排序的数值列，直接读 `task["facts"]["diff_cents"]`，不要再从中文句子里提取数字。

::: details 为什么不给模型一个任意字符串 summary 字段？
任意文本即使满足 JSON Schema，仍然可能夹带未经验证的承诺，例如“款项已经返还”。在这个教学场景里，需要的是一份可复核的账务说明，因此把模型能改变的内容限制在证据排列和解释重点上。如果业务确有自由文字需求，可以另设清楚标注的待审草稿，不允许从草稿反向触发动作。
:::

## 同一版式里的零、负数和未知

这里固定问“差额是多少”，用配套的离线渲染器。`rule_for` 根据核对状态定位规则，`summary.split("依据")[0]` 只截取最终文字中的结论部分，便于并排看三个数字。

```python [amounts.py]
from pathlib import Path
from tempfile import TemporaryDirectory
from reconcile import ledger, rules
from reconcile.gateway import Gateway, render

with TemporaryDirectory() as folder:
    db = Path(folder) / "amounts.db"
    ledger.seed(db)
    for order, timeout in [("REC-017", False), ("REC-021", False), ("REC-017", True)]:
        facts = ledger.check(db, order, "10:20", timeout=timeout)
        clause = rules.by_code(rules.rule_for(facts["status"]))
        draft = Gateway().compose("差额是多少", facts, clause)
        summary, action = render(draft, facts)
        print(order, facts["diff_cents"], summary.split("依据")[0])
```

```text
REC-017 0 两侧记录已匹配。账户减业务为 0 分。
REC-021 -3000 仅查到业务侧流水。账户减业务为 -3000 分。
REC-017 None 业务查询未得到可靠响应，状态未知。业务金额未知，无法计算差额。
```

零有依据，说明两侧可靠金额相等。负数代表账户侧比业务侧少，不能取绝对值后丢掉方向。`None` 表示没有足够依据做减法。`diff or 0` 会让第三行看起来也像差额为零，所以渲染器只在 `diff is None` 时显示未知。

延伸阅读 · [Pydantic 严格模式](https://docs.pydantic.dev/latest/concepts/strict_mode/) · [OpenAI 结构化输出与拒答处理](https://developers.openai.com/api/docs/guides/structured-outputs) · [下一章的证据校验](./verify)

**让大模型参与异常分析 · 15 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
