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
```

第二组集合完全一致，顺序却不同。要评估首位和排名还应看其他指标。精确搜索也可能与用户真正需要的依据不一致，另用人工标准答案评测业务效果。

## 本篇实际执行的索引实验

```sql
CREATE INDEX lab_h ON handbook_parts USING hnsw (embedding vector_cosine_ops);
CREATE INDEX lab_i ON handbook_parts USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 2);
```

脚本在两个独立的事务保存点分别建立索引并回滚。`EXPLAIN` 确认第三题分别使用 lab_h 和 lab_i。本次各自返回 A1、A3、A5。只有 12 条合成记录，专门在本事务里关闭顺序扫描偏好来观察计划。**不能据此宣布哪个索引更快**。不要把这个设置复制到线上。

## 有过滤条件却不足 K 条

近似索引先探索到一部分邻居，过滤后可能只剩很少。先做相同条件的精确查询，再检查探索范围、筛选列索引及分区策略。pgvector 的迭代扫描需要相应扩展版本支持，本次 0.6.2 环境未使用。授权过滤始终留在查询里。

::: details 自测 · IVFFlat 可以在空表上提前建好就不管了吗？
它需要有代表性的数据来形成分区。先导入数据再建索引，并在数据分布显著变化时复测。
:::

::: details 面试追问 · 怎样安排一次有参考价值的索引压测？
保持同一机器、数据快照、过滤条件和查询集。分别比较建索引时间、空间、P95 延迟和对精确 Top K 的召回率，标明缓存和并发条件。
:::

## 自己动手

在 PyCharm 中运行 `rag_labs/r15_indexes.py`。加一组只返回 A1 的候选，算出重合比例。再对照 verify_pg.py 的实际输出。

::: details 展开参考解法与验收结果
与精确前三项的重合为 1/3。实际索引实验要看 EXPLAIN 的计划，不要从结果相同推断必然走了索引。
:::

**Embedding 与向量检索** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [pgvector 官方用法](https://github.com/pgvector/pgvector) · [HNSW 论文](https://arxiv.org/abs/1603.09320)
