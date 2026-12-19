# 从业务需求提炼系统能力

产品给出一句话「把没到账的单子都挑出来，最好能自动解释」。如果直接写 `account_total != business_total`，你会漏掉两笔 5000 分扣减对应一笔 10000 分业务流水的情况。总金额相等，交易笔数却不符合业务约定。

## 先约定适用范围

第一版只处理**同一租户、同一教学日、同一币种、预期两侧各一笔正向交易**。订单号关联两侧，流水号识别单次事件。每条记录有发生时间与首次可见时间。退款和分拆履约另有语义，放到[毕业设计](./defense)再扩充。

把口头需求拆成三个角色。课堂用固定身份演示这三步，真实系统才需要映射到独立账号与审批权限。

| 角色 | 想完成的动作 | 不允许丢失的信息 |
|---|---|---|
| 对账人员 | 导入两侧数据，按时间筛查异常 | 哪个批次有冲突，哪些记录被去重 |
| 值班研发 | 针对一笔订单追问原因 | 当时可见的凭证、工具失败、适用版本 |
| 复核人员 | 确认看过证据，记录后续建议 | 原结论、复核意见与同一个任务编号 |

## 写一张决策表

从上往下判断，首个满足的条件生效。进入这张表之前，先确定本次可访问的订单范围。工具没有返回可靠结果时，不能继续用缺省金额做减法。

| 条件 | 状态 | 后续 |
|---|---|---|
| 本地没有可见订单 | `not_found` | 不调用外部工具，不透露是否属于别人 |
| 已知订单，业务查询不可信 | `unknown` | 保留已知凭证，差额为 null，复核 |
| 任一侧有多笔不同流水 | `duplicate` | 核查重复，不能按总金额通过 |
| 只有业务流水 | `business_only` | 复核订单关联 |
| 只有扣减，距扣减不足窗口 | `wait` | 告知复查时刻 |
| 只有扣减，已到窗口或超过窗口 | `missing` | 疑似缺单，转人工 |
| 各一笔，金额不一致 | `amount` | 给出带方向的差额并复核 |
| 各一笔，金额相等 | `matched` | 结束 |

`missing` 只表示按当前快照需要调查。若晚到数据随后出现，下次调查可以得到 `matched`，两份报告都保留。

## 把模糊要求写成可执行验收

先写样本，再讨论框架。下面这段可以直接放到一个新的 Python 文件中。暂时让程序只决定是否升级人工复核。

```python
def needs_review(status: str) -> bool:
    return status in {"unknown", "duplicate", "business_only", "missing", "amount"}

for case, status, expected in [
    ("空结果但未到截止", "wait", False),
    ("请求未完成", "unknown", True),
    ("复查仍为空", "missing", True),
]:
    assert needs_review(status) == expected, case
    print(case, expected)
```

这里的 `False` 只有在状态来自可信枚举时才有意义。如果上游把 `unknown` 拼成 `unkown`，这段简化程序会放行。对外接口应拒绝未约定值。Java 里从字符串还原枚举时也有相同问题。

## 把三个状态分开存

调查时的事实 `status=amount`、工作流所处位置 `state=WAITING_REVIEW`、报告来源 `model=fallback` 可以同时成立。人工签收后只改第二项。把三者都放在一个 `status` 字段里，审批完成时就无法追溯原始异常了。

::: details 自测 · 出现两个相同的流水号，应该返回 duplicate 吗
如果每个字段都相同，按同一事件重放处理，保留一次即可。若流水号相同而金额不同，导入环节整批拒绝，业务人员先澄清来源。如果流水号不同，两笔扣减才进入这张表里的 duplicate 分支。
:::

## PyCharm 动手 · 为陌生状态补一道保护

在上面的函数中加入一个有效集合。先故意传错一个字母，观察为什么原有测试没发现。验收要求是陌生值抛出异常，八个合法状态原样通过。

::: details 参考解法
```python
def checked_review(status: str) -> bool:
    automatic = {"not_found", "wait", "matched"}
    manual = {"unknown", "duplicate", "business_only", "missing", "amount"}
    if status not in automatic | manual:
        raise ValueError("未定义的排查状态")
    return status in manual

assert checked_review("unknown")
assert not checked_review("wait")
try:
    checked_review("unkown")
except ValueError as error:
    print(error)
```

预期打印「未定义的排查状态」。保留这个拼写反例，以后新增状态时也要明确它的处理策略。
:::

**从业务需求到项目架构 · 02 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
