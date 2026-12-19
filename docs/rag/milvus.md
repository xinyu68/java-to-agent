# Milvus 与向量数据库选型实战

售后手册存在 PostgreSQL 里，检索组想把向量拆到 Milvus。先给两个实现做同一份验收。Alice 能看到两份有效文档，另有一份已经废止、一份属于 Bob。最像问题的恰好是后两份。服务重启之后，答案还能只引用 Alice 的有效资料吗？

## 先算出四条记录的顺序

<<< @/../examples/try_milvus.py#records [try_milvus.py · 教学向量]

令查询向量为 `[1, 0]`。四行向量都是单位向量，余弦相似度等于第一维。没有权限条件时，3、4 并列第一。若先取两条再过滤，Alice 得到空列表。把身份和状态写成检索条件，正确的前两条是 1、2。

| 检查点 | PostgreSQL + pgvector | Milvus 本地实验 |
|---|---|---|
| 隔离条件 | SQL 的 `WHERE` | search 的 `filter` |
| 升降序 | `<=>` 返回余弦距离，升序 | COSINE 的结果字段名为 `distance`，值越高越相似 |
| 文档 1 | 距离 0.04 | 得分 0.96 |
| 运维边界 | 同库里的事务、约束、备份 | 本例只有本地数据目录，分布式部署要另测 |

## 打开集合并搜索

Milvus 把一类记录放在 collection 里。本例让客户端建立一个带整型主键和二维向量的集合，其他两个值放在动态字段里。真实服务应明确字段类型和兼容策略。教学用的 Alice 是固定测试身份，线上由服务端鉴权产生，不要拼接用户提交的过滤表达式。

```python [首次写入]
from pymilvus import MilvusClient

# uri 指向全新的本地实验目录，ROWS 为上表四行
client = MilvusClient(uri)
client.create_collection(collection_name="rules", dimension=2, metric_type="COSINE")
client.insert(collection_name="rules", data=ROWS)
client.flush(collection_name="rules")
```

<<< @/../examples/try_milvus.py#lookup [try_milvus.py · 一次向量搜索]

`data` 的外层是查询批次。这里只发出一个问题，所以先取 `[0]`，再遍历该问题的候选。评分时保留全精度，显示时才四舍五入。设置 `limit=2` 只保证最多两条。

## 在 PyCharm 复现重启和撤回

1. 下载[示例工程](/workshop.zip)，为选修实验单独创建 Python 3.12 虚拟环境。用 PyCharm 打开 `milvus_lab/requirements.txt`，安装 PyMilvus 3.0.4 和 Milvus Lite 3.2.2。Windows 也要显式安装后者。主教程的解释器可以保持不变。
2. 在运行配置里只给 `try_milvus.py` 选择这个解释器。右键运行。程序只使用临时目录，不需要账号或常驻服务。
3. 第一个进程写入、查询、关闭。第二个进程用相同的 `.db` 路径重开，执行 `client.load_collection(collection_name="rules")`，再删除 1 并重复查询。

```text [Windows x64 · Python 3.12 实测]
筛选 [(1, 0.96), (2, 0.6)]
重开 [(1, 0.96), (2, 0.6)]
删除 [(2, 0.6)]
```

我在复现实验时遇到两个容易混淆的问题。重新打开后报 `released` 时，集合已存在，需要先加载。关闭客户端后清理临时目录报 `WinError 32` 时，仍有 Arrow 文件映射占用文件。脚本让工作进程退出后再由父进程清理，避免把文件占用误诊成检索失败。这个版本的 `.db` 是目录，迁移前应核对实际存储布局。

::: details 动手 · 把第 4 行重新设为有效，哪一条会被挤掉？
把脚本里 id 为 4 的 active 改成 True。重新计算，首轮应为 [(4, 1.0), (1, 0.96)]。删除 1 后是 [(4, 1.0), (2, 0.6)]。先预测，再调整两处断言。Bob 始终不出现。
:::

## 怎么做一次有依据的选型

如果现有 PostgreSQL 能在目标并发下处理有过滤的 Top K，并且业务依赖事务内一起更新文档与向量，先保留[同库方案](./pgvector)。如果检索负载需要单独扩容，拿同一语料、相同向量和查询快照，对照候选系统。

- 用精确检索做基准，按租户规模、过滤比例和更新频率分组，分别记录 Recall@K、空结果率、P95、内存和索引重建时间。
- 写入后撤权，记录从提交到所有查询入口都不可见的时间。拆成两个存储时，用事务内事件表记录变更，消费方按文档版本幂等更新。在索引追上之前，回源检查权限和删除标记。
- 固定相同的请求预算与硬件，给出备份恢复步骤和月度成本。四行实验只验证接口语义，无法证明哪套系统在大流量下更快。

::: details 面试追问 · 两个系统都返回 0.96，能放一起排序吗？
先核对模型版本、向量归一化、距离定义与方向。pgvector 的余弦距离 0.96 对应相似度 0.04。不同表示空间即便同为相似度，也需要独立校准或采用[按名次融合](./rrf)。
:::

**Embedding 与向量检索** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [Milvus Lite 版本与安装](https://milvus.io/docs/milvus_lite.md) · [向量搜索](https://milvus.io/docs/single-vector-search.md) · [pgvector 距离与过滤](https://github.com/pgvector/pgvector)
