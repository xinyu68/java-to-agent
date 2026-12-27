# 构建规则入库与索引流水线

“业务查询超时不适用”是 R02 末尾的一句例外说明。如果切块只留下前面的“等待 15 分钟”，模型读到的材料会支持一个错误建议。这个问题要在构造索引时就开始处理。

## 一份规则如何进入检索

先手工走一条 R02-v1。在 2026-03-01，服务从 `demo-a` 的规则中选中这条有效版本。

```text [R02-v1 · 业务延迟宽限期]
业务侧查询成功但无记录时，从扣减发生起等待 15 分钟。到期仍为空，转人工复核。查询超时不适用。
```

| 阶段 | 输入 | 留下的结果 |
|---|---|---|
| 保存 | 编号、正文、生效区间 | 内置文档由代码提供，自建文档保存在 SQLite |
| 可见性筛选 | 服务端租户和业务日 | 当前身份可用的版本集合 |
| 切块 | 有效版本正文 | `R02-v1@0` 等片段编号 |
| 构造索引文本 | 版本号、标题和正文片段 | 可以按编号、标题和内容检索的文本 |
| 编码 | 片段文本 | 本地概念向量或选修模型向量 |
| 回取原文 | 命中片段 | 通过父文档编号取回完整有效规则，保留例外条件 |

小库按查询动态生成检索结构。这样即使刚追加一条规则，下一次查询也能看到它。代价是每次都要重新切块、算向量。后文的 PostgreSQL 实验也使用临时表，验证距离计算，尚未解决大规模增量建索引。

## 切块时为什么保留偏移量

这里每个片段最多 128 个 Python 字符，下一段向后移动 112 个字符，相邻两块最多重叠 16 个字符。短规则保持完整。标题和编号会额外拼在每段前面。

<<< @/../examples/reconcile/rules.py#chunks [reconcile/rules.py]

`yield` 每次产出一个二元组。`R20-v1@112` 表示正文从偏移量 112 开始，首字符的偏移量为 0。偏移按原正文计算，不包含后来拼接的标题。这个键在一次已选定租户的查询内可用。多租户共享索引还要把租户写入主键。

“超时不适用”恰好跨过第 128 个字符时，第一块末尾只剩“超时”。这段完整示例用不同的步长切同一份正文。

```python [boundary_text.py]
body = "甲" * 126 + "超时不适用"
for step in (128, 112):
    windows = [body[i:i + 128] for i in range(0, len(body), step)]
    print(step, [piece[-5:] for piece in windows])
    print(any("超时不适用" in piece for piece in windows))
```

```text
128 ['甲甲甲超时', '不适用']
False
112 ['甲甲甲超时', '超时不适用']
True
```

重叠能救下这个短语。如果一条例外跨越整个段落，16 个字符仍然不够。当前工程命中后返回整份小文档，单份正文限制在 2000 字。面对长文，可以按条款边界切分，把适用条件和例外放到同一个父节点，再按上下文预算回取。

## 两种向量究竟表示什么

默认 `encode` 查看八组自编词汇，命中该组任意词就记 1。例子中的 `卡住` 和 `超时` 在同一组，所以即使没有相同字面词项也能建立联系。

```text [按八个词组顺序排列]
卡住       [0, 0, 0, 0, 1, 0, 0, 0]
R05 正文   [0, 0, 0, 0, 1, 0, 0, 0]
R02 正文   [0, 1, 0, 0, 1, 0, 0, 0]
```

余弦相似度是点积除以两侧向量长度。第一和第二行相似度为 1，第一和第三行为 `1 / √2`，约 0.707107。R02 也含有“超时”，但那是一句排除条件。**命中同一个概念不能证明该规则适用。** 查询没有命中词表时，工程会跳过零向量，避免除零。

选修路径可以显式传入第五篇的 `Models()`。这个版本用 BGE 编码得到 512 维归一化向量，再计算点积。`matrix` 每行放一段，`matrix @ vector` 一次返回所有段与问题的相似度。

<<< @/../examples/reconcile/rules.py#neural [reconcile/rules.py]

## 选修 · 把距离计算移到 pgvector

当为当前运行配置设置了 `RECONCILE_PG_DSN`，工程使用指定的教学 PostgreSQL 库。它会尝试安装 `vector` 扩展，并在每次查询事务里创建临时表。只在隔离的练习环境使用。下面是向量已经绑定为参数时的查询。

```sql [pgvector 计算余弦相似度]
SELECT id, 1 - (v <=> %s::vector)
FROM rec_chunks
```

`<=>` 给出余弦距离。这里用 1 减距离，得到越大越相近的相似度，排序在 Python 侧完成。每个事务的表中只放同一维度、同一租户、同一天的可见片段。

下面是本机用过的一次性 PostgreSQL 对照。环境为支持 `pgserver` 的 Windows x64，依赖同[第五篇](../reference#rag)的 `retrieval/requirements.txt`。它使用内置八维词表，无需模型权重。

```python [verify_vectors.py]
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import pgserver
from reconcile import rules

with TemporaryDirectory() as folder:
    server = pgserver.get_server(Path(folder))
    try:
        os.environ["RECONCILE_PG_DSN"] = server.get_uri()
        rules.verify_pg()
    finally:
        server.cleanup()
```

```text
pgvector 与本地向量检索 4 题分数一致
```

这次对照用的是默认八维词表，本机验证环境为 PostgreSQL 16.2、pgvector 0.6.2。两边保留六位小数再比较。同一份向量在两个后端得到相同分数，说明距离计算一致，检索效果还需要单独测。

::: details 更换模型后，维度碰巧相同，可以只重算查询吗？
不同模型的向量坐标未必对齐。保留模型修订号、归一化配置和切块策略，按新版本重算文档后再切换查询。并行保存旧索引便于比较和回退。
:::

## 多一个字符，为什么会多出一块

`chunks` 在送出一个足以覆盖文末的片段后就会停止。下例先观察长度从 128 到 129 的临界点，再保持长度相同，只切换版本。

```python [version_keys.py]
from reconcile.rules import chunks

for version, size in [("v1", 128), ("v1", 129), ("v2", 129)]:
    doc = {"id": "R20-" + version, "title": "凭证", "text": "查" * size}
    print(size, list(dict(chunks(doc))))
```

```text
128 ['R20-v1@0']
129 ['R20-v1@0', 'R20-v1@112']
129 ['R20-v2@0', 'R20-v2@112']
```

第一行恰好已经覆盖文末。第二行还剩一个新字符，下一块从偏移量 112 开始，含前块末尾的 16 字和新的 1 字。第三行的偏移一样，版本已变，所以两个旧键都不能代替新版引用。这里仅用内存字典说明长度边界，工作台中已发布的同一版本不能改写。

## 怎样从键回到长正文

下面这份正文共 242 字，“补录”从偏移 240 开始。

```python [locate_chunk.py]
from reconcile.rules import chunks

doc = {"id": "R20-v1", "title": "凭证", "text": "查验" * 120 + "补录"}
for key, chunk in chunks(doc):
    start = int(key.split("@")[1])
    print(key, "补录" in chunk, len(doc["text"][start:start + 128]))
```

```text
R20-v1@0 False 128
R20-v1@112 False 128
R20-v1@224 True 18
```

第二段覆盖原文偏移量 112 到 239，右界不包含 240。最后一段只有 18 个字符，已经看到文末，循环应停止。

延伸阅读 · [pgvector 的距离运算](https://github.com/pgvector/pgvector#distances) · [第五篇的切块实验](../rag/chunks) · [中文 BGE 模型](https://huggingface.co/Xenova/bge-small-zh-v1.5)

**构建业务规则知识库 · 10 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
