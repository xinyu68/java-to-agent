# 实现混合检索与精确规则匹配

把下面三个问题交给同一个知识库。

- “R02 怎么规定？”需要精确识别编号。
- “接口卡住了。”规则写的是查询超时，没有“卡住”两个字。
- “R05 延迟。”提到了超时规则的编号，同时使用了更像宽限期的措辞。

第一种只查向量容易漏，第二种只查原词也容易漏。第三种即使两条路径都查到了结果，也需要决定谁排在前面。我们用同一套有效规则分步比较。

## 词法检索怎样给出分数

`tokens` 将英文字母与数字组合保留成一个词，例如 `R05` 变成 `r05`。连续中文按相邻两个字切分。“业务延迟”会得到“业务”“务延”“延迟”。这是容易复现的基线，有些切分没有语义。

这份小型 BM25 对每个查询词计算三件事。

1. 多少片段包含这个词？越少，权重通常越大。
2. 当前片段出现几次？重复有帮助，但增加到一定次数后收益逐渐变小。
3. 片段相对于平均长度有多长？篇幅长自然更容易包含查询词，需要适当校正。

<<< @/../examples/reconcile/rules.py#bm25 [reconcile/rules.py]

`n` 是可见片段总数，`df` 是含该词的片段数。`Counter` 保存每个词出现的次数，`doc.total()` 统计片段的词总数。文档长度等于平均长度时，`norm` 等于 1.2。此时词频从 1 增到 2，倍数从 `2.2 / 2.2 = 1` 变为 `4.4 / 3.2 = 1.375`，分数并未翻倍。

这段实现只处理上游筛过的非空片段集合。没有有效文档时，`search` 会直接返回空列表，避免在计算平均长度时除零。

## 两种检索分数怎样合并

拿 `R05 延迟` 跑一次默认样本。BM25 返回的 1.838975 和余弦相似度 0.707107 量纲不同，直接相加会让数值范围更大的方法主导排序。RRF 用**名次**融合。

| 规则 | 词法名次 | 向量名次 | RRF 计算 | 融合分 |
|---|---:|---:|---|---:|
| R02-v1 | 2 | 1 | 1/62 + 1/61 | 0.032522 |
| R05-v1 | 1 | 未出现 | 1/61 | 0.016393 |
| R08-v1 | 未出现 | 2 | 1/62 | 0.016129 |

两路都排在前面的 R02 超过了只在词法路径出现的 R05。R08 也能进入候选，因为“晚到”和“延迟”在同一组。两条向量的相似度相同时，示例按片段键确定先后，保证实验可复现。

<<< @/../examples/reconcile/rules.py#fusion [reconcile/rules.py]

常数 60 是本次实验选择的平滑参数。`rerank` 给显式命中的规则编号加 1，给包含完整原查询的片段加 0.1。它能把明确点名的 R05 提到前面。这个分数只用于排序，不能解释为概率。多段命中同一个规则版本时，仅保留该版本最高分的片段，避免一份长文占满前三名。

## 复现三道题的完整排名

这段配套代码使用小型词表与内置规则，无需额外启动数据库、模型或 HTTP 服务。

```python [compare_search.py]
from reconcile.rules import search

for query in ["R02", "卡住", "R05 延迟"]:
    print(query)
    for mode in ["bm25", "vector", "hybrid", "rerank"]:
        hits = search(query, mode=mode)
        print(mode, [r["id"] for r in hits])
```

```text
R02
bm25 ['R02-v1']
vector []
hybrid ['R02-v1']
rerank ['R02-v1']
卡住
bm25 []
vector ['R05-v1', 'R02-v1']
hybrid ['R05-v1', 'R02-v1']
rerank ['R05-v1', 'R02-v1']
R05 延迟
bm25 ['R05-v1', 'R02-v1']
vector ['R02-v1', 'R08-v1']
hybrid ['R02-v1', 'R05-v1', 'R08-v1']
rerank ['R05-v1', 'R02-v1', 'R08-v1']
```

如果只有手机，可以先遮住每题最后一行，按前两路的排名手算。第一题词表中没有编号对应的概念，所以向量候选为空。此时扩大 `k` 也没有作用。

## 选修 · 用本地神经网络复查一个失败样本

这条选修路径沿用[第五篇](../reference#rag)的 `retrieval/requirements.txt` 和 `fetch_models.py` 已校验的本地缓存。`Models()` 只读本地权重。默认工作台仍使用前面透明、可手算的方案。

```python [neural_search.py]
from rag.neural import Models
from reconcile.rules import search

models = Models()
for mode in ["vector", "rerank"]:
    hits = search("卡住", mode=mode, models=models)
    print(mode, [r["id"] for r in hits])
```

```text [本机量化模型实测]
vector ['R04-v1', 'R02-v1', 'R01-v1']
rerank ['R05-v1', 'R01-v1', 'R06-v1']
```

本机使用第五篇相同的 BGE 中文小模型和重排模型。短问法“卡住”在纯向量前三名中漏掉 R05，重排后它回到第一。注意 `k=3` 只限制**最终输出**。这次重排从融合后的前 20 个片段中取候选，八份简短规则有机会全部进入。若在重排前已经裁成三条，重排器无法从候选之外捡回 R05。模型版本或语料变化后，这份名次也可能变化。

::: details 为什么给规则编号加 1 也可能出错？
提问者可能引用了错误的规则，例如问“按 R02 处理超时吗”。精确匹配理应让用户看见 R02，但系统不能因此按 R02 判定故障。要由事实先确定状态，再核对适用规则和版本。下一章会构造这个反例。
:::

## 为什么放大一百倍也没有改变顺序

这里词法一路给 A、B，另一路只有 B。每一路先把分值换成名次。即使第一路的分值放大 100 倍，名次也保持不变。

```python [rank_test.py]
from reconcile.rules import fuse

normal = fuse({"A": 2, "B": 1}, {"B": 0.1})
scaled = fuse({"A": 200, "B": 100}, {"B": 0.1})
assert normal == scaled
print(sorted(normal, key=normal.get, reverse=True))
print(round(normal["A"], 6), round(normal["B"], 6))
```

```text
['B', 'A']
0.016393 0.032522
```

每一路只要名次保持不变，融合值就不变。代价也很直观，A 领先 B 一点和领先几百倍提供了相同的名次信息。

## 排名第 2 的正确规则，重排还能看见吗

下面把候选名次固定下来，单独研究重排前的窗口大小。词法一路先给 R02，再给 R05。另一路只有 R08。问题明确带有 R05，因此按当前的教学重排规则，R05 只要进入候选就能得到编号加分。

```python [candidate_window.py]
from reconcile.rules import fuse, rerank

lexical = [("R02-v1@0", 7), ("R05-v1@0", 4)]
parts = {"R02-v1@0": "延迟", "R05-v1@0": "超时", "R08-v1@0": "回放"}
for width in (1, 2):
    scores = fuse(dict(lexical[:width]), {"R08-v1@0": 1})
    final = rerank("R05", scores, parts)
    print(width, sorted(final, key=lambda k: (-final[k], k)))
```

```text
1 ['R02-v1@0', 'R08-v1@0']
2 ['R05-v1@0', 'R02-v1@0', 'R08-v1@0']
```

第一行已经丢掉 R05，调整重排权重没有办法把它找回来。第二行先留出两个位置，R05 才进入重排。这段用固定分数分离原因，和前面真实模型的输出分开看。

延伸阅读 · [BM25 参数](https://www.elastic.co/docs/reference/elasticsearch/index-settings/similarity) · [RRF 融合](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/reciprocal-rank-fusion) · [本地 BGE 重排模型](https://huggingface.co/Xenova/bge-reranker-base)

**构建业务规则知识库 · 11 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
