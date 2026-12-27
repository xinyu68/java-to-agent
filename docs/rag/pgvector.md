# 在 PostgreSQL 中使用 pgvector

把向量和文档元数据放在同一个 PostgreSQL 实例，可以在 SQL 里同时表达向量排序与业务范围。先用两个数看清距离和权限，再对照真实 512 维向量的查询结果。

## 从建表到查出最近的两条

这四条 SQL 分别启用扩展、建临时表、插入数据和查询。`vector(2)` 表示每行只能放两个分量。要执行它们需要装有 pgvector 的独立实验库和相应权限，下面直接给出结果。

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TEMP TABLE notes (
    id text PRIMARY KEY, owner text NOT NULL, embedding vector(2)
);
INSERT INTO notes VALUES
    ('A', 'alice', '[1,0]'), ('B', 'alice', '[0,1]'), ('C', 'bob', '[1,0]');
SELECT id, 1 - (embedding <=> '[1,0]'::vector) AS similarity
FROM notes WHERE owner = 'alice'
ORDER BY embedding <=> '[1,0]'::vector, id LIMIT 2;
```

```text [查询结果 · id 和 similarity]
A  1
B  0
```

A 的距离为 0，B 的距离为 1。C 与问题完全同向，仍然不属于 Alice 的候选。展示时将距离转换为相似度，排序表达式保留直接距离运算。

## 从 Python 传入参数

先用本地程序检查向量的序列化。传给驱动的是单独的参数，不能把用户名称或输入拼成一段 SQL。

<<< @/../examples/rag_labs/r14_pgvector.py [rag_labs/r14_pgvector.py]

```text
('alice', '[1.0, 0.0]', 2)
```

用 psycopg 查询时可以写 `WHERE owner = %s ORDER BY embedding <=> %s::vector LIMIT %s` 并把 params 作为 execute 的第二个参数。它对应 Java 中 PreparedStatement 的绑定方式。

## 先做一个没有模型的事务实验

上面的 `notes` 默认随连接结束而删除。这次创建的 `trial` 多写了 `ON COMMIT DROP`。把 B 移走，只留下同方向的 A 和 C，刻意让语义排序无法区分身份。即使两条向量完全一样，按当前身份也只能查出 A。

::: details 可选 · 只复现事务，不下载向量模型
下面的配套工程入口使用 [pgserver 与 psycopg](../reference#rag)，只启动一次性的本机实例。

```python
from pathlib import Path
from tempfile import TemporaryDirectory

import pgserver
from verify_pg import check_tables

with TemporaryDirectory() as folder:
    server = pgserver.get_server(Path(folder))
    try:
        check_tables(server.get_uri())
    finally:
        server.cleanup()
```

<<< @/../examples/verify_pg.py#transaction [verify_pg.py]

:::

| 观察点 | 结果 | 为什么 |
|---|---|---|
| 提交前，以 Alice 查询两条 | 只有 A | C 的距离也是 0，`WHERE` 已将它排除 |
| 提交后，原连接再次读取 | `临时表 42P01` | 表已删除，驱动抛出 `UndefinedTable`，没有得到空结果集 |
| 另开连接，按 Alice 查 `saved` | `普通表 [('A',)]` | 普通表已提交，两个连接属于同一实例 |

捕获特定异常后调用 `rollback()`，结束出错的事务。`saved` 保存了两个人的数据，换连接后仍需授权过滤。关闭并清理本次临时实例后，普通表也随目录消失。[PostgreSQL 的 ON COMMIT 选项](https://www.postgresql.org/docs/current/sql-createtable.html)还包括保留行和只删行。若使用 `ON COMMIT DELETE ROWS`，提交后表还存在，查询返回空列表。

## 再用 512 维向量做精确检索

`verify_pg.py` 使用两个本机模型和[选修依赖](../reference#rag)。脚本在本机启动临时 PostgreSQL，建扩展、写入 12 条合成记录，再验证身份和时间窗口。退出时停止实例并清理临时目录。不要把此教学实例作为可共享服务。

```text [本次运行摘录]
('16.2', '0.6.2')
exact ['A1', 'A3', 'A5']
```

这两个版本号分别是本次临时数据库和扩展的版本。十条可见资料的精确检索结果与 NumPy 的第三题相符。完整的参数化查询在 `rag/postgres.py`。如果已有独立实验库，可复用 prepare 与 nearest，在同一事务内调用。临时表声明了 ON COMMIT DROP，先提交会使后续查询找不到表。

::: details 建了 vector(2) 表，能直接写入本篇的中文向量吗？
不能。二维表只适合此处手算。实际实验是 vector(512)，表结构和编码器输出要匹配。
:::

::: details 向量检索为什么也要做参数绑定？
向量、用户和返回数量都是数据，结构由程序决定。索引名和可选排序表达式不能直接信任外部输入，应从预设列表选择。
:::

## 为什么普通表能跨连接查询

`verify_rag_eval_pg.py` 使用一次性实例里的**普通表**。第一条连接把 100 条记录写入 `chunks_v1` 并提交。第二条连接验证影子表与回滚，切换视图。第三条连接重新查询。关闭连接后仍能读到记录，程序退出时才销毁整个教学实例。不会连接你的业务库。

<<< @/../examples/verify_rag_eval_pg.py#query [verify_rag_eval_pg.py · 过滤后精确排序]

此处的 Alice 和日期都是冻结评测条件。100 条记录中 80 条对她可见。用实际业务身份替代常量时，同时修改每一路检索和评测的可见范围。结束日期采用开区间。表内 ID 在这个样本的单一租户下唯一，跨租户关联时用租户与 ID 的组合键。

## 100 道题的数据库对照

`verify_rag_eval_pg.py` 使用[配套的本机环境](../reference#rag)。检索使用真实 BGE 中文向量和 pgvector 余弦距离。回答由受控规则抽取。三种方法都开启相同的查询改写。融合时两路各取最多 10 项，按 RRF 排序。最终统一保留前三条。

| 方法 | 开发集证据找全 | 开发集整题通过 | 留出集整题通过 | 失败题 |
|---|---:|---:|---:|---|
| BM25 | 54/56 | 78/80 | 20/20 | Q32、Q72 |
| pgvector 精确查询 | 55/56 | 79/80 | 20/20 | Q71 |
| 两路融合 | 56/56 | 80/80 | 20/20 | 无 |

“证据找全”只计算开发集里存在标准证据的题。整题通过还要求动作、抽取值与引用匹配。题目由固定模板生成，同一商品共享措辞。留出集只换了商品，不能据此估计线上正确率。实际请求还需要单独测延迟、更新开销和生成质量。

::: details 三个记录文件中，两类漏召回怎样区分
程序末行打印报告目录。三个 JSONL 文件各 100 行。Q32 的问题是“海盐券退费要等几天”。BM25 前三名有 P03-e、P03-j、P03-a，漏了退款周期 P03-b。Q71 的问题是错误码 E-410 的处置，向量前三名都是相近的错误码条款，缺了精确命中 P07-d。比较 keys、gold、decision 和 citations。再到[分层评测](./ragas)区分召回损失与答案损失。
:::

## 维度相同，为什么仍需核对编码器

假设旧向量第一位表示“分钟”，第二位表示“预售”。新编码器只交换这两个位置。旧文档向量 `[1, 0]` 表示提到分钟，新查询向量 `[1, 0]` 却表示问预售。数据库能计算出完全相同的方向，语义已经错了。

应用需要同时管理编码器标识、维度、预处理规则和目标索引。即使两张表都是 `vector(2)`，也不要只靠列类型判断能否共用。下一步用[成对切换与回滚](./updates)观察同一问题的引用。

## 数据格式错与查不到数据，区别在哪

二维列的序列化函数 `as_vector` 收到三个数时，先在 Python 中抛出 `ValueError`，没有数据库查询。查询日换到 7 月 1 日时，向量格式不变，V2 进入有效集合，A1 退出，Bob 的 B1 仍不可见。这是日期和权限产生的合法结果。

**Embedding 与向量检索** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [pgvector 官方用法](https://github.com/pgvector/pgvector) · [pgserver 临时实例](https://pypi.org/project/pgserver/) · [PostgreSQL 行安全](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
