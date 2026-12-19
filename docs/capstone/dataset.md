# 为 AI 应用建立评测集

先别看回答写得顺不顺。下面两份结果都说「等待」，只有一份能交付。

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

总数是 30。冒烟题已经包括在开发集里。后十题加入了 `sample.csv` 的两笔新订单、截止边界和组合故障。发布包公开了答案，自动化测试也会运行它们，适合练习隔离评测流程。**一旦根据这些结果调优，它们就只能算回归题。** 需要独立成绩时，另请同伴保管一套未使用的新样本。

## 评分比一条断言多做了什么

<<< @/../examples/reconcile/evaluate.py#judge [reconcile/evaluate.py]

`Counter` 同时检查元素和出现次数，允许合法的先后顺序变化。若使用 `set`，两次相同查询会被压成一次。模型动作越权、重复执行、漏查证据都应留下不同的失败线索。

这里还有一个刻意保留的差别。纯规则方案无需给出检索条款，另外两种方案必须引用适用版本。若业务强制所有报告都有条款，那么应另设一个三方完全相同的交付标准，不能把两种分数混为一谈。

## PyCharm 动手 · 制造一次正确答案里的错误

在工程根目录新建练习文件，从第一题正常结果出发，追加一条未来证据。练习用临时库。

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
```

::: details 预期、变式与自测答案
输出 `wait 证据`。保持状态不变，把 `row["tools"]` 再追加一次 `business`，应同时提示「证据、动作」。如果只改了摘要里的一句话，当前评分器可能发现不了。需要额外增加报告一致性检查，或按人工量表盲评可读性。

给复查窗口写一道新题时，选择 `REC-020` 的 10:14 和 10:15。前者要等，后者需要复核。不要用被测的 `ledger.compare` 去生成期望值，否则实现和答案会一起犯错。
:::

**评测、优化与故障演练 · 25 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
