# 从八笔支付搭建经营数据集

一笔订单部分退款两次，数据库里应该有几行？要看表的**粒度**。粒度就是“一行究竟代表什么”。把一笔支付和一次退款分别存放，后面才能既算订单数，又查某次退款是否完成。

## 两张表怎样关联

`paid_order` 只收成功支付。一行是一笔支付订单，含店铺、订单号、地区、支付日。`refund` 一行是一条退款记录，含店铺、退款编号、订单号、状态、这条状态对应的日期。示例把每笔退款压成一条当前记录，不含完整状态变迁史。

<<< @/../examples/data_agent/fixture.py#tables [两张表的定义]

主键 `(tenant, oid)` 表示**在同一家店内**订单号唯一。退款表主键用了另一个字段 `rid`，所以同一订单可以有 r3、r4 两次退款。外键要求订单存在，而且属于同一家店。只写 `refund.oid = paid_order.oid` 会丢失后半个条件。

::: details 查看全部合成数据，包括容易串店的 06
<<< @/../examples/data_agent/fixture.py#rows [data_agent/fixture.py]
:::

两家店都有 06。店铺 A 的 r5 仍在处理，B 的 r8 已完成。若 A 的订单错误地关联上 B 的退款，A 二月的分子就从 2 变成了 3。这个错误与把同一订单算两次恰好都能得到 75%，诊断方式却不同。要看多出的编号来自哪一行。

## 用最小的一笔看清一对多

下面可以作为独立的 Python 文件阅读或运行，只用标准库。`:memory:` 表示连接关闭后数据就消失。`?` 是一个值的位置，后面的元组按顺序填值。

```python
import sqlite3
from contextlib import closing

with closing(sqlite3.connect(":memory:")) as db:
    db.execute("CREATE TABLE refund(tenant TEXT, rid TEXT, oid TEXT)")
    db.executemany("INSERT INTO refund VALUES(?,?,?)", [
        ("A", "r3", "05"), ("A", "r4", "05"), ("B", "r9", "05")
    ])
    sql = "SELECT rid FROM refund WHERE tenant=? AND oid=? ORDER BY rid"
    print(db.execute(sql, ("A", "05")).fetchall())
```

```text
[('r3',), ('r4',)]
```

这里给 B 额外造的 r9 仅用于这三行示意。`fetchall()` 返回行列表，每行只选一列，因此出现 `('r3',)` 这种单元素元组。拿到两行只说明两次记录属于同一单。要计算“有几笔订单发生过退款”，还要把它们折回一次。

## SQLite 和 PostgreSQL 两条复现路径

**默认入口** `verify_data_agent.py` 先生成只含课堂店铺 A 的 SQLite 文件，再以只读方式打开。它便于看关联错误、空分母和超时。**隔离实验** `verify_data_pg.py` 在一个临时 PostgreSQL 实例把两家店的数据同时装进去，验证即使忘了手写店铺条件，报表角色也只读到 A。

在 Windows x64 的可选实验中，PyCharm 选独立 Python 3.12 解释器，按 `production/requirements.txt` 安装扩展依赖后运行 `verify_data_pg.py`。本地回放使用 PostgreSQL 16.2、psycopg 3.3.10。脚本自己创建、关闭临时服务，不需要已有数据库地址。

```text [真实临时库输出]
PostgreSQL 160002
('report_a', 'on')
[('2026-01', 4, 1, None), ('2026-02', 4, 2, 1)]
两种查询 × 三个月一致，B 不可见
```

`on` 表示当前事务只读。月度结果最后一列是上一行的退款订单数，第一行没有上期，返回 `None`。第三个月没有支付记录，按已有记录分组时不会凭空出现一行。下一页会解释为什么这对窗口函数很重要。

这两种环境都用固定宽度 `YYYY-MM-DD` 的教学日期字符串。实际系统有小时、时区和跨日结算时，先把支付时刻归到业务日，校验日期类型，再计算边界，不能直接比较任意格式的字符串。

**从业务问题到数据口径 · 02 / 12** · [本篇目录](../catalog#data) · [运行与复现](../reference#data) · [下载示例工程](/workshop.zip)
