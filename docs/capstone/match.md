# 从零实现确定性对账引擎

账户侧合计 10000 分，业务侧也是 10000 分。可直接标记为已对齐吗？

| 订单 | 账户侧 | 业务侧 | 差额 |
|---|---|---|---:|
| REC-017 | TX-10086 一笔 10000 分 | BZ-017 一笔 10000 分 | 0 |
| REC-019 | TX-019-A 和 TX-019-B 各 5000 分 | BZ-019 一笔 10000 分 | 0 |

这个业务约定每笔订单每侧最多一条有效流水。REC-019 有两条不同的扣减证据，哪怕差额为零，仍需要人工确认。`duplicate` 表示违反了当前笔数约束，不能据此声称用户遭受了重复扣款。

<ReconcileLab kind="match" />

## 先分清消息重放和两次业务动作

前三列分别记录来源、流水号和整数分。下面只保留区分重放与重复所需的三个字段。

```python [distinct_entries.py]
events = [
    ("account", "TX-019-A", 5000),
    ("account", "TX-019-A", 5000),
    ("account", "TX-019-B", 5000),
    ("business", "BZ-019", 10000),
]
unique = {}
for row in events:
    if unique.setdefault(row[1], row) != row:
        raise ValueError("同号流水内容冲突")

for side in ("account", "business"):
    amounts = [n for source, tx, n in unique.values() if source == side]
    print(side, len(amounts), sum(amounts))
```

```text
account 2 10000
business 1 10000
```

第一次遇到编号，`setdefault` 保存整行并返回它。再遇到相同编号，方法返回已保存的那一行。两行内容不同就停止，不能用后到的值覆盖先到的值。Java 中用 `Map.putIfAbsent` 做相似操作时注意首次插入的返回值通常是 `null`。

## 把优先级写成决策表

每次计算只接收一个订单、一个排查时点和该租户可见的两侧记录。按表从上往下匹配，第一条符合即结束。课堂故障开关仅模拟业务侧超时。

| 条件 | `status` | 下一步 |
|---|---|---|
| 业务查询超时 | `unknown` | 业务金额和差额留空，转人工 |
| 双侧均无可见记录 | `not_found` | 对外只说明未找到 |
| 任一侧有多个不同流水号 | `duplicate` | 保留全部证据，转人工 |
| 只有业务流水 | `business_only` | 转人工核对关联键 |
| 只有扣减，未满宽限期 | `wait` | 给出下次复查时间 |
| 只有扣减，已到或超过期限 | `missing` | 疑似缺单，转人工 |
| 两侧各一条，金额不同 | `amount` | 列出差额，转人工 |
| 两侧各一条，金额相同 | `matched` | 结束本次核对 |

“成功查空”和“没有拿到结果”必须在调用边界区分。后一种情况下，将业务金额补零会让下游误以为差额等于全部扣减。即使用户催促，也只能展示已知事实。

## 从表落到代码

`minute` 把合法的同日 `HH:MM` 转换为零点起算的分钟数。`clock` 负责格式化复查时间。`entries` 来自已经校验过、按租户隔离的读取层。函数本身不访问数据库或模型。

<<< @/../examples/reconcile/ledger.py#compare [reconcile/ledger.py]

读这段程序时，留意三处容易被改错的细节。

- 宽限期从扣减**发生时间**计算。10:00 扣减，10:08 才可见，15 分钟的期限仍是 10:15。
- 差额统一定义为账户侧减业务侧。REC-018 得到 1000 分，REC-021 只有业务记录，得到 -3000 分。它们只是可见记录的算术差值，不能直接用于补账。
- `proof` 提供本次计算使用的流水号。空查询与超时没有业务流水号，排查端还应保留调用结果和执行轨迹，解释这两种空缺。

## 只改一个条件做对照

下面从配套引擎导入 `compare`，内存中只有一笔 10:00 的扣减。前三次均成功查空，最后一次业务超时。四个输出字段是状态、建议复查时刻、当前差额、是否需要人工复核。

```python [boundary.py]
from reconcile.ledger import compare

entries = [dict(order_id="REC-020", side="account", tx_id="TX-020",
                cents=8000, occurred="10:00", visible="10:00")]
for at, timeout in [("10:14", False), ("10:15", False), ("10:16", False), ("10:16", True)]:
    result = compare("REC-020", at, entries, timeout=timeout)
    print(result["status"], result["retry_at"], result["diff_cents"], result["review"])
```

```text
wait 10:15 8000 False
missing None 8000 True
missing None 8000 True
unknown None None True
```

10:14 还差一分钟，10:15 刚到截止点，10:16 已超过截止点。后两次查空都得到 `missing`，因为判断等待使用严格小于。最后一次同样是 10:16，却连查询都没完成，差额和业务金额都只能是 `None`。

::: details 如果业务允许分两次扣减呢？
原来的笔数约束已经失效。先引入分期编号、允许的笔数及每期金额，再验证各期是否齐全。直接删除重复分支，会让误扣和真实分期无法区分。没有这类证据时先转人工。
:::

## 10:15 已经判了缺单，10:17 还能匹配吗

这次把迟到的 BZ-020 放进完整输入。它发生在 10:03，首次可见时间是 10:17。下面的每次调用都重新从同一份事件计算。

```python [late_entry.py]
from reconcile.ledger import compare

entries = [
    dict(order_id="REC-020", side="account", tx_id="TX-020",
         cents=8000, occurred="10:00", visible="10:00"),
    dict(order_id="REC-020", side="business", tx_id="BZ-020",
         cents=8000, occurred="10:03", visible="10:17"),
]
for at, timeout in [("10:15", False), ("10:17", False), ("10:17", True)]:
    result = compare("REC-020", at, entries, timeout=timeout)
    print(at, result["status"], result["proof"], result["diff_cents"])
```

```text
10:15 missing ['TX-020'] 8000
10:17 matched ['TX-020', 'BZ-020'] 0
10:17 unknown ['TX-020'] None
```

第一份报告保留当时查空的证据，第二份多了业务凭证，第三份只保留可信的账户凭证。后来对上了也不应把第一份报告改写成当时已匹配。

## 重放的判断也适用于退款吗

[第 5 章](./model)区分了“同一个事件再次投递”和“两笔不同事件”。同一快照里，扣减 10000 分，退款 A 已完成 2000 分，原样重放一次只算一次。退款 B 的 500 分还在处理中，确认净额为 8000。若 A 又变成 2500 分，需要拒绝冲突。这里单独按退款状态核算，不能把退款当成第二笔正向扣减。完整实现与边界见[第 32 章](./defense)。

延伸阅读 · [Python 字典的 setdefault](https://docs.python.org/zh-cn/3.12/library/stdtypes.html#dict.setdefault) · [Java 8 Map.putIfAbsent](https://docs.oracle.com/javase/8/docs/api/java/util/Map.html#putIfAbsent-K-V-)

**实现对账业务核心 · 07 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
