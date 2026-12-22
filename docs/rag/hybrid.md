<script setup>
import RagLab from '../.vitepress/theme/RagLab.vue'
</script>

# 关键词与向量混合检索

同一个知识库，错误码适合精确匹配，口语问题却可能和原文没有共同词项。混合检索让两条路径同时提出候选，再决定哪些材料值得往后传。

## 切换同一批问题，先看前两列结果

第一题是错误码，第六题是口语退款问题。点任意编号核对原句。对勾表示该片段属于事先人工标出的依据。分数来自同一份冻结的实验数据，每次切换都在浏览器内完成。

<RagLab mode="ranking" :sample="5" />

## 先看联合候选带来了什么

第六题的 BM25 没有匹配词，向量检索将 A4 放在第一位。反过来查 E10086，向量检索的第一位是 A10，关键词检索却直接返回 A6。这里先把两个候选列表合并，保留同一片段的来源。

<<< @/../examples/rag_labs/r18_hybrid.py#collect [rag_labs/r18_hybrid.py]

```text
A6 {'词': 1, '向量': 2}
A10 {'向量': 1}
A8 {'向量': 3}
```

同一片段在两路命中，保留两个排名，但只占一个候选位置。代码返回的顺序是第一次看到的顺序，还没有完成相关性排序。下一章用 RRF 确定最终排名。

## 这个实验如何复现

`rag/cases.py` 中有 12 条自编记录。固定 Alice 与观察日，得到十条有效材料。以查询为单位，中文双字词 BM25 与 BGE 向量各取最多六条。按片段键融合后再选六条，送入重排器。页面只展示各路前三条，重排首位可能来自之前没显示的第四到第六名。

本次第三题“钱被扣了，买的东西怎么还没来？”向量首位是 A1，融合后却变成 A3。两路都支持 A3，只有向量支持 A1。融合能补足候选，也可能改变一个原本正确的排名。

## 换到百题集，逐条核对谁补回了证据

下面使用另一组实验。`verify_rag_eval_pg.py` 把 100 道合成题分成 80 道开发题和 20 道核验题。这里仅分析开发题。三条路径使用相同的查询改写、身份与生效时间，分别运行 Python BM25、BGE 向量配合 pgvector 精确检索、两路各取 10 条再用 RRF 融合。最后都保留前三条，未运行交叉编码器。

80 道开发题中有 56 道标了依据，包含需要同时看两份材料的冲突题。另外 24 道没有可用依据，留给拒答评估。下表对这 56 道题逐题检查**前三条是否包含全部指定依据**。这与网页八题实验的分母不同。

| 路径 | 依据齐全 | 缺少依据的题号 |
|---|---:|---|
| BM25 | 54 / 56 | Q32、Q72 |
| pgvector | 55 / 56 | Q71 |
| RRF | 56 / 56 | 本组没有 |

先读 Q32“海盐券退费要等几天？”。该题未被规则扩展成“退款周期”。商品名相同的其他条款也能匹配，BM25 前三条是 `P03-e、P03-j、P03-a`，都没有答案。向量第一名 `P03-b` 是要找的退款条款，融合后仍在第一名。

再读 Q71“错误码 E-410 如何处置？”。向量前三条 `P03-d、P06-d、P08-d` 都是相近的处置说明，但编号不对。BM25 把正确的 `P07-d` 放在首位，融合保住了它。这里能证明的是向量前三条缺失，不能据此推断向量前十条也缺失。

::: details 自己核验 · 为什么说相对 BM25 净增加两题？
在 PyCharm 运行[数据库实验](./pgvector)后，用下面的函数读取运行时打印的报告目录。文件夹由调用方传入，不依赖固定路径。三份结果按题号关联，避免依赖行序。

```python
import json
from pathlib import Path

def compare(folder):
    def complete(name):
        lines = (Path(folder) / f"{name}.jsonl").read_text("utf-8").splitlines()
        rows = [json.loads(line) for line in lines]
        return {r["id"] for r in rows if r["split"] == "dev" and r["complete"]}

    a, b, c = map(complete, ("bm25", "pg", "rrf"))
    print(sorted(c - a), sorted(a - c))
    print(sorted(c - b), sorted(b - c))
```

第一行输出 `['Q32', 'Q72'] []`，第二行是 `['Q71'] []`。左列显示新增，右列显示损失。还要核对三组题号与金标一致。若另一批数据补回三题又挤掉两题，净增长只有一题。此处没有用正确率替代拒答安全性或端到端答对率。
:::

## 实际服务如何降级

查询 `E10086` 时关键词返回 A6，向量服务超时。能否继续回答，取决于剩余证据和业务约定。若把超时统一转换为 `[]`，下游会误以为两路都执行完了。类比 Java 中两个 `CompletableFuture`，要分别保存正常返回、异常和超时。给两路设置共同截止时间，并使用同一份身份和版本约束。

先给下面四组输入写预期，再独立实现一个函数，接收两个无参检索函数和 `allow_degraded`。本例约定失败时不放行任何候选。只在允许降级且另一路还有证据时继续。返回值的三项依次是状态、带路别和排名的候选、失败分支。

| 关键词 | 向量 | 允许降级 | 返回 |
|---|---|---|---|
| A6 | 超时 | 是 | degraded，只有 A6，记录向量超时 |
| A6 | 超时 | 否 | failed，不进入生成 |
| 查空 | 超时 | 是 | failed，无法断定两路都没资料 |
| 查空 | 查空 | 是 | empty，正常查空 |

::: details 在 PyCharm 对照 run 与 test_fallback
<<< @/../examples/rag_labs/r18_hybrid.py#fallback [rag_labs/r18_hybrid.py]

<<< @/../examples/tests/test_rag_practice.py#fallback [tests/test_rag_practice.py]

`Mock(side_effect=TimeoutError)` 模拟适配器抛出的超时，调用时立即失败。这里按顺序收集结果，只测分支策略，不会创建并行任务或计时。保留 `collect` 中的原始名次，方便下一节排查融合。把第二路改成返回 `["A6"]`，应得到 `ok` 和一条同时带两路名次的候选。
:::

教学服务未开启本机模型时，显式请求向量检索会返回 503。这属于配置状态。本节的故障处理练习独立于默认服务。连接真实服务时只捕获约定的临时故障，遇到权限校验失败要立即中止。

::: details 自测 · 为什么不用 BM25 的 1.999 加上余弦的 0.36 直接比较？
两者量纲和分布都不同，单纯加法容易被其中一路主导。先建立排名融合基线，再考虑在独立验证集校准权重。
:::

::: details 面试追问 · 怎么验证增加第二路召回值得？
记录每个问题相对单路新增的正确证据、被挤掉的正确证据、时间与资源增量。对最终 Top K 复测，不能只看候选池扩大。
:::

## 自己动手

在 PyCharm 中运行 `rag_labs/r18_hybrid.py`。模拟关键词为空、向量非空，再模拟两路都为空。

::: details 展开参考解法与验收结果
第一种能保留所有向量候选及其排名。第二种返回空字典。这是没有候选，不能与接口超时共用一个成功状态。
:::

**关键词检索、混合检索与重排序** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [pgvector 官方用法](https://github.com/pgvector/pgvector) · [Elastic RRF](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/reciprocal-rank-fusion) · [先检索再重排](https://sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html)
