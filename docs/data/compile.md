# 从结构化意图生成候选 SQL

现在有了一份很短的候选，二月、退款订单占比、按地区。它还不能被数据库直接执行。下面把**验证结构**、**选择查询**和**绑定值**三步分开，对应 Java 后端熟悉的请求对象、业务方法和预编译参数。

## 让候选只有三种职责

<<< @/../examples/data_agent/query.py#intent [data_agent/query.py · 查询合同]

`Literal` 只接受列出的字面值。`extra="forbid"` 会拒绝额外的 `tenant`、`sql`、`limit` 字段。`frozen=True` 让已校验对象不再随意改字段。`WINDOWS` 把允许的月份翻译成一对日期边界，避免让模型自己推算每月最后一天。

这个例子只开放一种指标和一个分组，月份有三个选项。多个指标时，可以用一张注册表把已验证的指标名路由到不同的查询生成器。当前没有按“退款金额”计算的模板，看到这类候选就拒绝。

## 一步一步生成查询

先在脑中写下外层“从 paid_order 选该店二月的支付”。对每行找是否有当月完成退款。每笔得到 0 或 1，再按地区加总。最后才限制结果行数。

<<< @/../examples/data_agent/query.py#compile [data_agent/query.py · 查询模板和绑定]

最容易填反的是第一个问号。它先出现在内层 `r.changed_on < ?`，对应下月起点。其次才是外层店铺、支付起点、支付终点和行数。传参顺序由 SQL 中问号出现的顺序决定。

```python
from data_agent.query import Query, compile_query, proposal

plan = Query.model_validate(proposal("2026-02"))
sql, args = compile_query(plan, tenant="A", limit=4)
print(args)
print(sql.count("?"))
```

```text
('2026-03-01', 'A', '2026-02-01', '2026-03-01', 5)
5
```

传 4 为什么变成 5？多取一行用来辨认“恰好四行”和“结果还有更多”。若真的拿到第五行，程序需要提示缩小范围。把前四行偷偷当成全量，会使比例和解释都失真。

## 为什么不能把列名也当参数

`SELECT ? FROM paid_order` 给问号绑定字符串 `"region"`，得到的是每行同样的文字 region，并不会读取地区列。值可以绑定，表名、列名和排序方向属于结构。这里把地区直接写进经过审核的模板，拒绝未登记的结构。

即使模型发回一段看起来正确的 SQL，这个入口也不会执行。它接受的是受约束的意图，最终语句由应用生成。准备开放更自由的查询前，需要重新设计结构校验、数据库权限和隔离，不能只在提示词中写“请只读”。

参数绑定的具体规则可查 [Python 3.12 sqlite3 参数占位符](https://docs.python.org/zh-cn/3.12/library/sqlite3.html#how-to-use-placeholders-to-bind-values-in-sql-queries)。

**生成与约束查询 · 06 / 12** · [本篇目录](../catalog#data) · [运行与复现](../reference#data) · [下载示例工程](/workshop.zip)
