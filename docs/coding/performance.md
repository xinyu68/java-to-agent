# AI 辅助数据库与性能优化

排查工单归属时，有人建议“每笔订单单独查一次工单表，原来的查询再加索引”。这个方案有机会修复位置错配，但还留下两个问题。SQL 是否已经有可用索引？如果一批有八笔，是否真的需要八次网络往返？

这一章使用同一批工单做独立的性能实验。**返回错误票号是已经复现的功能问题，查询慢需要单独取证。**

## 先让 AI 检查现状

```text [只读 SQL 分析任务]
请根据下面的 DDL 和查询分析。先列已有索引、查询条件、排序与返回字段。
如果认为缺少索引，给出验证办法和一个会推翻建议的执行计划。
分别讨论扫描成本与跨服务读取次数。没有实测数据时不要估算提速百分比。
不要执行 DDL，也不要扩大查询的数据范围。
```

观察这张教学账本。

```sql
CREATE TABLE ledger(
    owner TEXT, task TEXT, order_id TEXT, ticket_id TEXT UNIQUE NOT NULL,
    PRIMARY KEY(owner, task, order_id)
);
SELECT order_id, ticket_id FROM ledger
WHERE owner=? AND task=? ORDER BY order_id;
```

`owner` 和 `task` 作为等值条件限制了组合主键的前两列。同一范围内的记录再按第三列 `order_id` 排列。看到助手建议新建 `(owner, task, order_id)`，第一件事是查现有主键对应的访问路径。对这张表，重复创建同序索引通常不会提供新的查找方式。

另外，主键中有订单号，不代表查询可以省略所有者和任务范围。把查询改成只按订单号查，可能同时读到 J1 与 J2 两轮调查的工单。性能优化也必须遵守数据边界。

## 在临时表上看索引做了什么

为了看清差异，下面使用没有主键的独立中间表 `staging`，共 1,000 个任务，每个任务两条记录。整个实验在内存 SQLite 中运行，不连接外部数据库。

`owner` 和 `task` 负责选中同一批订单，`order_id` 决定这一批返回的顺序。下面的完整示例每次只保留一个待比较的索引。`plan` 的每一行取第 4 列描述，两个查询参数从占位符传入，索引列名只来自程序内固定的三种选择。

```python [staging_plan.py]
import sqlite3
from contextlib import closing

with closing(sqlite3.connect(":memory:")) as db:
    db.execute("CREATE TABLE staging(owner, task, order_id, ticket_id)")
    db.executemany("INSERT INTO staging VALUES (?,?,?,?)", [
        ("alice", f"J{i}", key, f"T-{i * 1000 + n}")
        for i in range(1, 1001) for n, key in enumerate(["A17", "A18"], 1)
    ])
    sql = "SELECT order_id, ticket_id FROM staging WHERE owner=? AND task=? ORDER BY order_id"
    params = ("alice", "J1")
    expected = [("A17", "T-1001"), ("A18", "T-1002")]
    for columns in ("", "owner, task", "owner, task, order_id"):
        if columns:
            db.execute(f"CREATE INDEX staging_scope ON staging({columns})")
        rows = db.execute(sql, params).fetchall()
        assert rows == expected
        plan = db.execute("EXPLAIN QUERY PLAN " + sql, params)
        print([r[3] for r in plan], rows)
        if columns:
            db.execute("DROP INDEX staging_scope")
    print("只查用户", db.execute("SELECT count(*) FROM staging WHERE owner=?", ("alice",)).fetchone()[0])
```

```text [本机 SQLite 的一次输出]
['SCAN staging', 'USE TEMP B-TREE FOR ORDER BY'] [('A17', 'T-1001'), ('A18', 'T-1002')]
['SEARCH staging USING INDEX staging_scope (owner=? AND task=?)', 'USE TEMP B-TREE FOR ORDER BY'] [('A17', 'T-1001'), ('A18', 'T-1002')]
['SEARCH staging USING INDEX staging_scope (owner=? AND task=?)'] [('A17', 'T-1001'), ('A18', 'T-1002')]
只查用户 2000
```

| 索引 | 如何定位 | 本次是否单独排序 |
|---|---|---|
| 没有 | 扫描中间表 | 是 |
| 用户、任务 | 找到这个用户的这次调查 | 是 |
| 用户、任务、订单 | 定位后按订单号读取 | 计划未显示额外排序 |

前面三行都和独立预期的两对值相同。最后一行只统计用户，不再限定任务，范围放大到 2,000 条。如果漏掉 `task`，修改前后两个方案仍可能返回相同的错误集合。代码中的 `assert` 直接对照预期，能排除这种情况。

这里没有测量端到端延时。SQLite 的计划文本可能随版本、统计信息和数据规模变化，测试只断言结果的正确性。对于真实服务，还要在可控环境中比较查询次数、返回行数、连接池等待、数据库执行耗时和请求延时分布。不要把这份 SQLite 计划直接解释成 MySQL 或 PostgreSQL 的计划。

## N+1 与索引是两个问题

假设查一批任务用一次请求，接着每个订单各请求一次核验接口。每批 n 条时一共 `1 + n` 次请求。八条对应九次。若业务端支持按用户与任务批量返回映射，变为一次任务读取加一次批量核验。在本篇最多八条的契约下，读取后还要对比完整的待审集合。

| 观察 | 下一项验证 |
|---|---|
| 单条 SQL 很快，整体仍慢 | 每次请求执行了几次相同的远程调用，是否排队等连接 |
| 全表扫描但表只有四条记录 | 调整数据规模与分布，确认扫描成本是否值得优化 |
| 计划已经用索引，延迟仍不稳定 | 统计连接获取、锁等待、传输和反序列化耗时 |
| 批量查询后速度变快但漏了订单 | 比较优化前后的逐单映射，缺失证据要拒绝确认 |

配套 Java 发送方用 `Ledger.find` 演示逐笔读映射，课堂实现只有合成数据。若改成真正的远程逐单读取，应先测量，再决定是否改为按受信任的任务范围批量读取。即使批量返回有序，客户端也必须根据订单号配对。

::: details 为什么不给性能测试写死一段执行计划字符串？
优化器可能因为版本、数据或统计信息改变计划却仍然高效。先断言身份、结果、顺序一致。需要控制性能时，使用代表性数据集、稳定环境和有解释力的阈值，把计划作为诊断证据保存。
:::

::: details 把 ticket_id 也加入组合索引会不会更快？
有机会形成覆盖索引，减少回表读取。代价是索引更宽，写入、存储和缓存成本上升。每次只返回两行的样本很难证明有收益，应比较真实工作负载的读写比例、计划和延时。
:::

::: details 和配套程序里的 explain 有什么区别
`coding/receipts/diagnosis.py` 的 `explain` 做首尾两次对照，`verify_receipts.py` 会打印这两次的执行计划。正文另加了中间的双列索引，便于看清能定位和能免排序之间的差别。
:::

**AI 辅助故障排查与性能优化** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [SQLite EXPLAIN QUERY PLAN](https://sqlite.org/eqp.html) · [SQLite 多列索引和排序](https://www.sqlite.org/queryplanner.html) · [Python 3.12 sqlite3](https://docs.python.org/3.12/library/sqlite3.html)
