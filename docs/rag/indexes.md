# HNSW 与 IVFFlat 索引

精确检索在十条资料上很方便，扩大到百万级之后可能遇到延迟问题。近似最近邻（ANN）允许用少量召回损失换取更低的搜索成本。先知道它可能漏掉谁，再讨论索引参数。

## 两条不同的近路

**HNSW** 建立多层邻居图。上层负责较大范围移动，下层逐步细化。`m` 影响图连接规模，`ef_construction` 控制构建阶段的候选范围，`hnsw.ef_search` 影响查询时的探索宽度。提高探索范围通常需要更多计算。

**IVFFlat** 先把已有向量聚成若干分区，检索时只访问较近的一些分区。`lists` 决定分区数，`ivfflat.probes` 决定探查多少区。数据量或分布改变后要重新评估分区质量。

## 用集合计算近似检索的损失

这里给出假想的搜索结果，训练自己区分“找得快”和“找得全”。

<<< @/../examples/rag_labs/r15_indexes.py [rag_labs/r15_indexes.py]

```text
2/3 ['A3']
3/3 []
2/3 ['A3'] 顺序扫描，先核对 SQL 与数据
```

第二组集合完全一致，顺序却不同。要评估首位和排名还应看其他指标。精确搜索也可能与用户真正需要的依据不一致，另用人工标准答案评测业务效果。

## 少一条结果，就能认定 HNSW 漏召回吗

在 PyCharm 运行 `rag_labs/r15_indexes.py`。第三组是故意制造的排查题。基准返回 A1、A3、A5，实验只返回 A1、A5，执行计划给出 `Seq Scan on handbook_parts`。先把它记到实验报告里。分母应填 2 还是 3？下一步该不该调 `hnsw.ef_search`？

::: details 对照报告和排查顺序
精确 Top 3 是参照，交集为 A1、A5，所以重合为 2/3，缺失 A3，返回数为 2。若分母用返回数，反而会得到看似完美的 2/2。

这份单表计划没有使用 HNSW。相同快照、权限、日期、K 和距离下，顺序扫描精确排序不应无故少一条。先对比 SQL、参数和事务可见性，再看应用是否在取回后去重或截断。只有确认使用了目标近似索引，才值得调它的搜索参数。本例只读一行预设计划，复杂查询必须定位到实际扫描目标表的节点。
:::

## 本篇实际执行的索引实验

```sql
CREATE INDEX lab_h ON handbook_parts USING hnsw (embedding vector_cosine_ops);
CREATE INDEX lab_i ON handbook_parts USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 2);
```

脚本在两个独立的事务保存点分别建立索引并回滚。`EXPLAIN` 确认第三题分别使用 lab_h 和 lab_i。初次两者都返回 A1、A3、A5。复跑时 HNSW 仍返回这三条，IVFFlat 返回 A1、A5、A9。对照同轮精确结果，后者的集合召回是 2/3，漏掉 A3。近似索引的构建和候选选择会影响结果，不要将某次顺序写成固定断言。只有 12 条合成记录，专门在本事务里关闭顺序扫描偏好来观察计划。**不能据此宣布哪个索引更快**。不要把这个设置复制到线上。

在 PyCharm 运行上一章的 `verify_pg.py`，从输出中依次找 `exact`、方法名、`Index Scan using` 与 `Filter`。在 `test_indexes` 里先记下原始计划，再注释掉 `SET LOCAL` 那一行重跑，比较扫描节点。小表改用顺序扫描是合理选择，具体取决于统计信息和成本估计。

<<< @/../examples/rag/postgres.py#plans [rag/postgres.py]

`EXPLAIN (ANALYZE, BUFFERS)` 会实际执行这条只读查询。`Limit` 下的节点说明怎么找候选，`Filter` 说明实际检查了哪些约束。计划中超长的向量行会截短显示。精确基线用 ID 打破同分，近似查询保留直接距离升序和 `LIMIT` 以便走索引，同分边界也可能造成集合差异。参考 [pgvector 的索引与过滤说明](https://github.com/pgvector/pgvector#filtering)。

## 有过滤条件却不足 K 条

近似索引先探索到一部分邻居，过滤后可能只剩很少。先做相同条件的精确查询，再检查探索范围、筛选列索引及分区策略。pgvector 的迭代扫描需要相应扩展版本支持，本次 0.6.2 环境未使用。授权过滤始终留在查询里。

::: details 自测 · IVFFlat 可以在空表上提前建好就不管了吗？
它需要有代表性的数据来形成分区。先导入数据再建索引，并在数据分布显著变化时复测。
:::

::: details 面试追问 · 怎样安排一次有参考价值的索引压测？
保持同一机器、数据快照、过滤条件和查询集。分别比较建索引时间、空间、P95 延迟和对精确 Top K 的召回率，标明缓存和并发条件。
:::

## 怎样判断该调索引，还是先改过滤方案

在真实库做对照时，先固定相同的向量、租户、查询日期和 K。对照组用精确检索，实验组只在一条事务中调整一个参数。先看执行计划，再谈指标。

```sql [在已建相应索引的独立实验库里分别运行]
BEGIN;
SET LOCAL hnsw.ef_search = 80;
-- 在这里对带租户条件的同一条向量查询执行 EXPLAIN (ANALYZE, BUFFERS)
ROLLBACK;

BEGIN;
SET LOCAL ivfflat.probes = 2;
-- 换成 IVFFlat 测试库并复用相同的查询和过滤条件
ROLLBACK;
```

`ANALYZE` 会实际执行查询。确认计划用了目标索引，记录返回条数、被过滤行、耗时和相对精确结果的交集。若只有两个分区而 probes 也设为 2，规划器可能直接选择精确搜索。先看计划，别把它记成一次成功的近似加速。

::: details 算一算 · 过滤后只有 3 条，K 仍为 10，召回上限是多少？
假设精确查询只返回 3 条，近似查询返回同样 3 条，相对精确基准的召回为 3/3。若精确查询返回 10 条，近似结果只返回其中 3 条，则是 3/10。两种情况都看到 3 条，优化方向完全不同。先按业务条件核实可见集合。
:::

## 自己动手

在 PyCharm 中运行 `rag_labs/r15_indexes.py`。加一组只返回 A1 的候选，算出重合比例。再对照 verify_pg.py 的实际输出。

::: details 展开参考解法与验收结果
与精确前三项的重合为 1/3。实际索引实验要看 EXPLAIN 的计划，不要从结果相同推断必然走了索引。
:::

**Embedding 与向量检索** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [pgvector 官方用法](https://github.com/pgvector/pgvector) · [HNSW 论文](https://arxiv.org/abs/1603.09320)
