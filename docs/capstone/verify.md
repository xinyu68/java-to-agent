# 校验模型证据与业务结论

REC-019 的账户侧有两笔扣减，流水号分别为 TX-019-A、TX-019-B，每笔 5 000 分。业务侧有一笔 BZ-019，金额 10 000 分。到了 10:05，程序发现两侧总和相等，但账户侧出现了两笔不同的扣减，状态为 `duplicate`。

现在模型给出下面这份草稿。它是合法 JSON，每个字段的类型也都正确。其中有两个错误，一处在结论里，另一处藏在少掉的一条凭证中。

```json [待审草稿]
{
  "status": "matched",
  "evidence": ["TX-019-A", "BZ-019"],
  "rule": "R04-v1",
  "focus": "reason",
  "layout": ["decision", "evidence", "next"]
}
```

第一处，模型把金额相等当作正常。第二处，它漏掉了 TX-019-B。恰好这一条会改变复核人员对重复扣减的判断。只检查“出现过的流水编号都是真的”就会放过第二个问题。

## 先写清验收条件

| 要验证的内容 | 正例 | 反例 |
|---|---|---|
| 状态一致 | `duplicate` | `matched` |
| 证据完整 | 三条证据各一次，顺序可变 | 漏掉 B，或多写一次 A |
| 规则一致 | 当前租户和调查日已核准的 `R04-v1` | 另一条规则、失效版本 |
| 呈现完整 | 结论、证据、建议各一节 | 建议出现两次、证据缺失 |

`reconcile/gateway.py` 中的纯函数不查询数据库，也不再请求模型。输入是已通过类型校验的 `Draft`、确定性对账结果与当前规则编号。任何一项不符就抛出 `ValueError`。

<<< @/../examples/reconcile/gateway.py#validate

[`Counter` 来自 Python 标准库 `collections`](https://docs.python.org/zh-cn/3.12/library/collections.html#collections.Counter)。它保留每个值出现的次数。用集合比较虽然允许调换顺序，但也会抹掉重复。直接比较两个列表又过于严格，当用户要求先看业务侧证据时，顺序不同完全合理。

```python [只用 Python 标准库即可运行]
from collections import Counter

expected = ["A", "B", "C"]
for actual in (["B", "A", "C"], ["A", "A", "B", "C"], ["A", "C"]):
    print(expected == actual, set(expected) == set(actual),
          Counter(expected) == Counter(actual))
```

```text [列表相等、集合相等、计数相等]
False True True
False True False
False False False
```

如果证据本身允许按批次拆分，还要选择更精确的键。这里用 `tx_id` 足够，因为已限制在同一租户，数据库也用租户与流水号作联合主键。跨租户结果不能混在一起做计数。

<ReconcileLab kind="verify" />

## 失败以后保留什么

按照错误出现的位置选择后续动作。

1. **用户只有某个订单号，没有可见数据。** 返回 `not_found`，跳过模型和工具。不要通过不同错误文字暴露其他租户是否有这笔订单。
2. **业务接口未返回可信结果。** 保留已知账户流水，状态为 `unknown`，转人工。模型无法替代缺失的证据。
3. **规则命中错误。** 保留程序计算的 `facts`，拒绝自动出具带建议的结论，等待人工核对适用条款。
4. **事实已齐，模型添加了一笔不存在的流水。** 拒绝这份草稿，使用本地可信模板。报告可以继续生成，`model` 记录 `fallback`。

第三种和第四种决定了是否可以直接展示下一步建议。只有第四种已经具备用正确数据生成安全报告的条件。

## 回退以后，证据和任务还在吗

下面使用[配套工程](/workshop.zip)中的离线分支。`invalid` 故障会把草稿的证据替换成 `["FAKE"]`，随后运行与真实模型相同的事实校验。

```python [exercise_16.py]
from pathlib import Path
from tempfile import TemporaryDirectory

from reconcile import agent, ledger

with TemporaryDirectory() as folder:
    db = Path(folder) / "verify.db"
    ledger.seed(db)
    result = agent.investigate(db, "REC-019", fault="invalid")
    print(result["status"], result["facts"]["diff_cents"])
    print(result["model"], result["state"])
    print(result["summary"])
    assert "FAKE" not in result["summary"]
```

```text [离线输出]
duplicate 0
fallback WAITING_REVIEW
发现多笔不同流水，需核实重复处理。依据 TX-019-A、TX-019-B、BZ-019、R04-v1。请人工复核。
```

候选草稿的 `FAKE` 遇到真实凭证清单，计数不相等，`validate` 抛出异常。`compose` 返回原始事实构成的本地模板。因此输出仍同时保留三条凭证、差额 0、等待复核。单看 `fallback` 无法知道这三件事是否成立。

::: details 两个租户的规则 ID 恰好相同，validate 能发现错租户吗？
它只比较已经核准的规则编号，不能单独发现来源错误。租户、日期和目录核对必须在 [retrieve](./context) 完成。可以给检索函数换一个返回其他租户同名规则的替身，确认候选不会被提交给模型。
:::

## 凭证都在，仍会被拒绝的报告

同一单 REC-018 有两条凭证。`model_copy(update=...)` 在这里专门用来造反例，不承担外部输入校验。先复制一份原始事实，结束后再比较，确保处理错误草稿没有修改本地结果。

```python [report_checks.py]
from copy import deepcopy
from reconcile.gateway import Gateway, validate

facts = {"status": "amount", "proof": ["TX-018", "BZ-018"], "retry_at": None}
original = deepcopy(facts)
draft = Gateway().compose("差额", facts, {"id": "R03-v1", "text": "核实差额"})
for change in [
    {"evidence": ["BZ-018", "TX-018"]},
    {"evidence": ["BZ-018", "TX-018", "TX-018"]},
    {"evidence": []},
    {"layout": ["evidence", "next", "next"]},
]:
    try:
        validate(draft.model_copy(update=change), facts, "R03-v1")
        print("通过")
    except ValueError as exc:
        print(exc)
print("本地事实未变", facts == original)
```

```text
通过
证据不完整或被替换
证据不完整或被替换
报告缺节或重复
本地事实未变 True
```

第一行只交换顺序。第二行多出一个 TX-018，第三行缺掉全部证据。最后一份候选的凭证完全正确，却重复了建议段，缺少结论段。每个段落名都合法，合在一起仍然不合格。

下一步 · [让调查流程选择合适的只读动作](./routing)

**让大模型参与异常分析 · 16 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
