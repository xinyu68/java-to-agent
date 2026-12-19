# 使用 Spring AI 实现 RAG

P40 已经付款，为什么还没有发放？只看付款时间容易套用普通商品的处理规则。业务服务查到 P40 是**预售**后，还得找到预售对应的规则，再查约定日期。漏掉“预售”这个条件，整条检索链就可能走错。

这一章把[第五篇的检索链路](../rag/pipeline)缩成两份文档、一个 Java 向量库和两次提问。让模型仅报告是否收到目标条款，便于区分“没查到”和“查到了却没用好”。

## 看懂这两条教学语料

| 编号 | 放入索引的文本 | 仍须从业务系统取得 |
|---|---|---|
| A1 | 普通商品需检查付款后经过的分钟数 | 付款时间、当前业务时间、发放状态 |
| A2 | 预售商品先查约定日期 | 商品类型和约定日期 |

它们是缩写的课堂规则。订单实时状态适合走只读工具，规则文本适合被检索和引用。决定该用户能看到哪些规则之后，再做相似度排序，不能把权限寄托在模型身上。

## 用三个数字手算一次相似度

为了把检索过程拆开看，我们给 `EmbeddingModel` 一个很简单的实现。向量的第一维表示是否出现“普通”，第二维表示是否出现“预售”，最后一维固定为 0.1，让无关键词的文本也有非零长度。

```java
float[] encode(String text) {
    return new float[] { text.contains("普通") ? 1 : 0, text.contains("预售") ? 1 : 0, 0.1f };
}
```

把问题“预售商品怎么查？”编码为 `[0, 1, 0.1]`。比较两个向量时，用点积除以两个长度的乘积，即[余弦相似度](../rag/distance)。

| 文档或问题 | 向量 | 与预售问题的相似度 |
|---|---|---|
| A2 | `[0, 1, 0.1]` | 1 |
| A1 | `[1, 0, 0.1]` | 0.01 / 1.01，约 0.0099 |
| “发票怎么开？” | `[0, 0, 0.1]` | 约 0.0995 |

阈值设成 0.8 后，预售问题保留 A2，发票问题与两条规则的相似度都过低。`topK(1)` 表示最多取一条，检索可以返回零条。

## 把检索放到模型前面

<<< @/../examples/hybrid/ai/src/test/java/lab/ai/RulesTest.java [RulesTest.java]

读代码时关注这四个接口。

- `EmbeddingModel` 的文档入口和批量文本入口共用 `encode`，避免入库与查询使用不同表示。`Embedding` 中的下标用于对应原批次位置。
- `SimpleVectorStore` 在内存里保存文档和向量，方便单次测试。测试进程退出后，下次重新写入两条语料。
- `SearchRequest` 约束返回数量和相似度。`QuestionAnswerAdvisor` 在模型前检索并组织增强后的问题。
- `ChatClient` 接收问题。这里的模型探针检查最终用户消息里是否出现完整 A2 条款，不去调用外部大模型。

```text
命中 A2 / 没有 A2 证据
```

注意第二句只说明探针没看到 A2。如果错误地召回 A1，同样会打印第二句。区分这两种情况时，应直接检查检索结果，不要只根据答案猜测。

## 再加一层验收

在 IDEA 的 `RulesTest.retrieval` 中，把这两次查询放到 `store.add(...)` 之后。这样能同时确认召回的文档和最终送入模型的上下文。

```java
var docs = store.similaritySearch(SearchRequest.builder()
        .query("预售商品怎么查？").topK(1).similarityThreshold(0.8).build());
assertEquals(1, docs.size());
assertEquals("A2 预售商品先查约定日期", docs.getFirst().getText());
var missing = store.similaritySearch(SearchRequest.builder()
        .query("发票怎么开？").topK(1).similarityThreshold(0.8).build());
assertEquals(0, missing.size());
```

生产验证还要看文档 ID、版本与可见范围。探针用字符串包含关系只适用于这里固定的输入。如果提问者本来就写入了“A2 预售商品先查约定日期”，即便没有检索也会触发命中。真实系统应从检索记录核对引用来源，缺少支撑时降级为提示补充资料。

Python 和 Java 可以分别实现检索逻辑，也能通过同一检索服务复用结果。直接共享向量索引前要核对模型版本、向量维数、归一化、分词方式和权限过滤。碰到相似度突然变化，先回放同一条语料和查询，比较两侧向量与排序，再排查生成模型。

::: details 自测 · 为什么不能把 0.8 带到所有向量库？
本例分数由手写三维向量决定。真实模型、距离度量和索引策略都会影响分数分布。需要在带正负例的验证集上重新选阈值。
:::

::: details 面试追问 · Java 自己能做 RAG，何时还需要 Python？
若语料和权限都在 Java 服务侧，调用成熟向量存储和简单增强已经够用。若还要复用 Python 的解析器、训练好的重排模型和评估流程，可以把检索能力集中在单独服务，保留一套索引与质量指标。
:::

## 自己动手

把第一条问题替换成“预订的商品怎么查？”，先预测结果，再运行 `RulesTest`。如果想让它命中 A2，修改一次编码规则，确保文档和查询继续走同一个实现。

::: details 展开参考解法与验收结果
原编码只匹配“预售”，因此第一条命中断言会失败。把 `encode` 里第二维的条件替换成下方表达式。

```java
(text.contains("预售") || text.contains("预订")) ? 1 : 0
```

重建索引后，预订问题应命中 A2，发票问题仍为空。这里把两个词作为同义词是教学假设，业务中需先确认是否适用。
:::

延伸阅读 · [Spring AI 的 QuestionAnswerAdvisor](https://docs.spring.io/spring-ai/reference/1.1/api/retrieval-augmented-generation.html) · [检索权限隔离](../rag/access)

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)
