# AI 辅助数据库与持久层开发

本章只看数据库。Agent 生成了一条看起来符合要求的 SQL，过滤当前用户，按创建时间倒序，再取一页。为了检验它，先把页大小改成 1。

```sql [待审查的候选查询]
SELECT id, created, status
FROM investigation_jobs
WHERE owner = :owner AND created < :last_created
ORDER BY created DESC
LIMIT :limit;
```

Alice 的 03、02 都在第 200 秒创建。假设第一条取到 03，带着 200 再查只会得到 01。02 到哪儿去了？

## 分解一条容易漏数据的查询

需要两处配套修改。`ORDER BY` 要明确相同时间时谁在前，继续翻页的 `WHERE` 也必须按照同一对列判断“之后”。只改其中一个仍然可能漏行。

```sql [下一页的边界条件]
SELECT id AS task_id, created, status
FROM investigation_jobs
WHERE owner = :owner
  AND (created, id) < (:last_created, :last_id)
ORDER BY created DESC, id DESC
LIMIT :take;
```

这里的 `:take` 由服务端计算为 `limit + 1`。参数由数据库驱动绑定。第一张表格的 03、02 是为了阅读方便的简写，存入数据库的是固定长度任务号。

把行值比较展开，下式更容易在代码审查时逐项核对。

```sql [相同逻辑的显式条件]
WHERE owner = :owner
  AND (
       created < :last_created
       OR (created = :last_created AND id < :last_id)
  )
```

外层括号不能随手删除。若写成 `owner = :owner AND created < :t OR (...)`，后一个分支可能绕开 owner 条件。建议让 AI 构造“另一个用户时间刚好相同，且 ID 更小”的反例，验证两个分支都受权限条件约束。

## 一个无需启动服务的对照实验

这个完整示例只使用 Python 自带的 SQLite。这里故意用两位简写任务号，并新增 Bob 的 00 作为边界样本。

```python [row_boundary.py]
import sqlite3

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE t (id TEXT PRIMARY KEY, owner TEXT, created INTEGER)")
db.executemany("INSERT INTO t VALUES (?, ?, ?)", [
    ("03", "alice", 200), ("02", "alice", 200),
    ("01", "alice", 100), ("00", "bob", 200),
])
query = "SELECT id FROM t WHERE owner=? AND {} ORDER BY created DESC, id DESC"
cases = [
    ("created < ?", (200,)),
    ("created <= ?", (200,)),
    ("(created, id) < (?, ?)", (200, "03")),
    ("created < ? OR (created = ? AND id < ?)", (200, 200, "03")),
    ("(created < ? OR (created = ? AND id < ?))", (200, 200, "03")),
]
for condition, args in cases:
    rows = db.execute(query.format(condition), ("alice", *args))
    print([row[0] for row in rows])
db.close()
```

```text
['01']
['03', '02', '01']
['02', '01']
['02', '00', '01']
['02', '01']
```

第一行漏了 02，第二行重复 03，第三行刚好得到 02、01。

第四行意外出现 Bob 的 00。SQL 里 `AND` 比 `OR` 先结合，这个条件实际表示“属于 Alice 且时间更早，或者同一时间编号更小”。第二个分支没有限制归属。第五行只多一对外层括号，把两条时间分支一起放回 Alice 的范围，结果恢复正确。

这里 `format` 只替换程序中写死的五种 SQL 条件，外部请求值全部用占位符传递。不能把用户输入直接当作条件文本。

## 从 SQL 回到实际的 SQLAlchemy 实现

```text [给 Agent 的持久层任务]
复用 production.jobs.jobs 的 Core 表对象。
先写只读 list_tasks，首次直接读取，后续按 owner 与 cursor 查锚点。
查询和排序使用同一组列，返回摘要。多取一行判断结束，不做单独计数。
请标明数据库方言前提，给出同秒并列与非法游标的测试。
不要新增写接口或改动第十篇共享表模型。
```

<<< @/../examples/coding/history/query.py

从输入到输出，数据会经过下面四处。

1. `select(*fields)` 只取三列，任务号映射为 `task_id`。内部请求键、请求体、追踪载体和完整证据根本不会进入列表结果。
2. 若带了 cursor，用 `owner + id` 查出 `(created, id)`。查不到直接抛出 `InvalidCursor`，不再查列表。
3. `tuple_` 生成行值比较。`order_by` 与边界使用相同两列。当前示例使用 SQLite，迁移到其他数据库时先验证语法、排序规则和执行计划。
4. 上限为 2，取到 3 行，只返回前两行。下一页从第二行之后开始。恰好取到 2 行时已经没有更多结果，因此游标为 null。

::: details 查看四条记录和教学索引的创建方式
<<< @/../examples/coding/history/fixtures.py

只对新建的临时数据库执行一次。已有应用应通过正式的数据库迁移流程管理索引，并验证创建成本和回退方式。
:::

## AI 建议增加索引，需要什么证据

```sql [教学索引]
CREATE INDEX ix_history
ON investigation_jobs (owner, created DESC, id DESC);
```

列表按 owner 做等值限制，后两列与排序顺序一致。这个索引让数据库有机会按用户和目标顺序读取。锚点本身有主键，仍要核实所属人。仅从四条记录跑得快，无法证明哪个索引适合线上负载。数据规模、写入频率和用户分布都需要实测，详见[第 22 章](./performance)。

::: details 为什么不直接比较 UUID 任务号的大小来确定哪条更新？
本例的任务号独立于创建时间。它只用于打破同一时刻的并列关系。默认新旧顺序仍由 created 决定。用随机任务号代替时间，会让不同时刻的任务失去业务顺序。
:::

::: details 如果排序列允许 null 呢？
SQL 中与 null 进行一般大小比较可能得到未知值，使相关行在条件过滤时丢失。先定义 null 在业务上代表什么，再明确排序位置、边界比较和历史数据清理方式。课堂固定样本和原任务提交路径都写入了创建时间。
:::

## 多加一万条别人的记录，结果会变吗

`verify_history_paths.py` 在四条固定样本之外加了 10,000 条其他用户的任务。Alice 在 03 后面查两条，正确结果始终是 02、01。下面比较同一段 SQLAlchemy 查询实际发送的 SQL 和参数，使用 SQLite 的 `EXPLAIN QUERY PLAN` 查看读法。

| 临时库中的索引 | 返回 | 本次查询计划的关键信息 |
|---|---|---|
| 去掉 `ix_history`，保留原有约束 | 02、01 | 借已有索引按 owner 查，另有 `USE TEMP B-TREE FOR ORDER BY` |
| 恢复 `ix_history` | 02、01 | `SEARCH … USING INDEX ix_history`，利用 owner 和两列边界，未出现额外排序 |

这里不能写成“没有新索引就全表扫描”。旧约束同样能帮助定位用户，差别在于随后还要单独排序。执行计划显示这一次的选择，没有给出线上延迟或写入成本。

::: details 实际用于比较的代码
`capture` 来自[第 11 章](./design)。它依次记录核对锚点和读取页面的语句，`statements[-1]` 才是这一页的查询。删除和重建索引只发生在新建的临时库中。

<<< @/../examples/verify_history_paths.py#explain
:::

**AI 辅助日常业务开发** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [SQLite 行值比较](https://www.sqlite.org/rowvalue.html) · [SQLAlchemy 查询构造](https://docs.sqlalchemy.org/en/20/tutorial/data_select.html) · [SQLite 查询计划与多列索引](https://www.sqlite.org/queryplanner.html)
