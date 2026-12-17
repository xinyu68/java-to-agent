# 在 PostgreSQL 中使用 pgvector

把向量和文档元数据放在同一个 PostgreSQL 实例，可以在 SQL 里同时表达向量排序与业务范围。先用两维向量读懂操作，再运行实际的 512 维实验。

## 三条 SQL 连起来看

仅在独立实验库执行。需要服务器已安装 pgvector，并且当前用户有启用扩展的权限。下面的临时表只在当前连接中存在。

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

A 的距离为 0，B 的距离为 1。C 与问题完全同向，仍然不属于 Alice 的候选。展示时将距离转换为相似度，排序表达式保留直接距离运算。

## 从 Python 传入参数

先用本地程序检查向量的序列化。传给驱动的是单独的参数，不能把用户名称或输入拼成一段 SQL。

<<< @/../examples/rag_labs/r14_pgvector.py [rag_labs/r14_pgvector.py]

```text
('alice', '[1.0, 0.0]', 2)
```

用 psycopg 查询时可以写 `WHERE owner = %s ORDER BY embedding <=> %s::vector LIMIT %s` 并把 params 作为 execute 的第二个参数。它对应 Java 中 PreparedStatement 的绑定方式。

## 用 PyCharm 跑一个真正的数据库

先按[环境说明](../reference#rag)安装选修包并准备两个模型。运行 `verify_pg.py`，它只在本机启动临时 PostgreSQL，建扩展、写入 12 条合成记录，再验证身份和时间窗口。退出时停止实例并清理临时目录。不要把此教学实例作为可共享服务。

```text [本次运行摘录]
('16.2', '0.6.2')
exact ['A1', 'A3', 'A5']
```

这两个版本号分别是本次临时数据库和扩展的版本。十条可见资料的精确检索结果与 NumPy 的第三题相符。完整的参数化查询在 `rag/postgres.py`。如果已有独立实验库，可复用 prepare 与 nearest，在同一事务内调用。临时表声明了 ON COMMIT DROP，先提交会使后续查询找不到表。

::: details 自测 · 建了 vector(2) 表，能直接写入本篇的中文向量吗？
不能。二维表只适合此处手算。实际实验是 vector(512)，表结构和编码器输出要匹配。
:::

::: details 面试追问 · 向量检索为什么也要做参数绑定？
向量、用户和返回数量都是数据，结构由程序决定。索引名和可选排序表达式不能直接信任外部输入，应从预设列表选择。
:::

## 自己动手

在 PyCharm 中运行 `rag_labs/r14_pgvector.py`。用三个数调用 as_vector 并保持 dim 为 2。选做数据库实验时修改观察日到 7 月 1 日。

::: details 展开参考解法与验收结果
第一步应抛 ValueError。数据库实验里 V2 在切换日进入可见集合，A1 退出，B1 仍不能被 Alice 读取。脚本内有这两条断言。
:::

**Embedding 与向量检索** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [pgvector 官方用法](https://github.com/pgvector/pgvector) · [pgserver 临时实例](https://pypi.org/project/pgserver/) · [PostgreSQL 行安全](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
