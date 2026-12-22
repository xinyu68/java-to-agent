# 用 LangChain 组合检索流程

前面已经亲手写过分词、BM25、向量检索和证据检查。现在把它们放到 LangChain 里。目标是更换实现时保留同一份输入、同一套权限判断和同一批验收题。

## 把框架对象对应到已有代码

| 对象 | 做什么 | 和前面哪一步对应 |
|---|---|---|
| Loader | 从文件或其他来源读出内容 | [解析](./loaders) |
| Document | 在 page_content 放正文，在 metadata 放来源 | [元数据](./metadata) |
| TextSplitter | 将文档拆成具有来源信息的片段 | [切块](./chunks) |
| Embeddings | 分别提供问题和文档向量 | [模型与编码](./models) |
| VectorStore | 存储向量并提供相似检索 | [NumPy](./topk) 与 [pgvector](./pgvector) |
| Retriever | 以问题为输入，返回一组 Document | [多路检索](./hybrid) |
| Runnable | 用统一调用方式组合检索与后处理 | [组织证据](./context) |

## 保持 BM25 不变，只替换调用方式

本例从 `rag/cases.py` 取出 Alice 在指定日期可读的十条短材料。A6 标题包含 E10086。先猜测返回值是文档、编号还是自然语言。

<<< @/../examples/verify_chain.py [verify_chain.py]

```text
['A6']
```

`LocalRetriever` 覆写检索方法。列表内部的临时行号用于找回对象，返回前通过 metadata 取回原始编号。`search | ids` 表示前一步返回的文档列表交给下一步提取来源 ID。只运行 `fragments("E10086", DOCS, "alice")` 就能查看未被转换的 Document。

这里的材料短于窗口，正文不需要实际拆成多段。真实文档被切开后，子段还需要独立位置，否则只保留父文档 ID 会让两段引用无法区分。这个检索器提前过滤了固定用户数据，不要作为所有用户共用的全局对象。

## 同一条 E10086 出现两次，引用该落在哪一段

先在纸上构造一篇长文。第一行是 `E10086`、一个空格和 60 个「甲」，第二行把甲换成乙。第一行长 67，换行再占 1 个字符，第二行从 68 开始。窗口长 100，整篇放不下。这里优先按换行切，第一段的长度超过目标重叠量 10，切分器不会为了凑足 10 个字符强行截取这一段的尾巴。

在 PyCharm 打开 `verify_chain.py`。把 `add_start_index` 关掉，再运行 `tests/test_rag_practice.py` 的 `test_fragments`。`id` 仍然都是 A6，但元数据缺少起点。重新打开该选项，给每条命中做一次原文切片验证，再切换到 Bob。

::: details 两段都要回到原文
<<< @/../examples/tests/test_rag_practice.py#fragments [tests/test_rag_practice.py]

验收要求两个父编号都是 A6，起点集合恰好为 `{0,68}`，逐段切片都与 `page_content` 相同，Bob 得到空列表。若提前把结果转成父 ID 并去重，第二个位置就找不回来了。
:::

[TextSplitter 的 add_start_index](https://reference.langchain.com/python/langchain-text-splitters/base/TextSplitter) 默认关闭。它记录的是相对于送入切分器的字符串的位置。Python 字符索引和 Java 的 UTF-16 下标遇到部分表情等字符时并不相同。跨语言回查要约定文本版本和偏移单位，保留切片核对。存在重复文本或额外清洗时也要检查位置是否对应预期段落。

## 再替换为向量存储

准备好[本地模型](./models)后，运行根目录 `chain_vectors.py`。它把第五篇已有的编码方法适配到 Embeddings，文档编码不加前缀，查询编码加检索前缀。示例把已授权材料放进内存向量库，再查询第三题。

::: details 查看可运行的向量检索版本
<<< @/../examples/chain_vectors.py [chain_vectors.py]
:::

```text [本机实测前三名]
['A1', 'A3', 'A5']
```

与 [NumPy](./topk) 和 [pgvector](./pgvector) 的顺序一致。内存向量库在进程结束后消失，适合核对接口与数据流。这里整条写入 `c.text`，所以 `start_index=0` 指向包含标题和换行的完整字符串。上一段实验只切正文。两种偏移不能混用。将检索器接到模型前，继续执行预算、引用和无依据检查。应用自己的数据权限不会因使用框架自动生效。

## 让两种实现跑同一套权限与排序测试

仅检查 A6 是否出现，容易漏掉同分排序和跨租户过滤的问题。把框架放在一个简单的接口背后，接入前面的[百题实验](./dataset)。调用时传入问题、已按身份和日期筛选的 `Chunk` 列表、最多返回几项。返回值只允许包含这些片段的业务编号。

下面的 `lexical(query, records, k)` 即 `ordered(bm25(query, records), k)`。与前面的短例不同，它直接使用原始键参与同分排序，避免第 10 个临时编号按字符串排在第 2 个之前。返回文档里的 `metadata` 同时保存编号与标题。

<<< @/../examples/rag_eval/langchain_search.py#search [rag_eval/langchain_search.py]

在工程根目录临时建一个文件运行下面几行。两条路径都先进行同样的查询改写，比较完整结果，连候选顺序也应一致。

```py [compare_retrievers.py]
from rag_eval import evaluate
from rag_eval.langchain_search import search

direct = evaluate(rewrite=True)
via_chain = evaluate(search, rewrite=True)
print(len(via_chain), via_chain == direct)
print(via_chain[35]["keys"])
```

```text
100 True
['P03-b', 'P02-b', 'P00-b']
```

这次切换只改变了框架边界。换成向量检索时允许排序变化，仍要求每个 ID 可见、唯一、数量不超上限。若两种检索器返回相同编号但文字不同，应先核对文档版本。本实验在拿到 ID 后统一从已授权快照读取正文，避免直接信任适配器附带的内容。

::: details 故障演练 · 适配器给出 Bob 的内部结算规则会怎样？
将 `evaluate(search, rewrite=True)` 暂时改为 `evaluate(lambda q, records, k: ["P00-h"])`。这个键属于 Bob。程序在生成前抛出 `ValueError`，不会打印对应内容。生产环境还要在存储查询中限制可见范围，最终检查只提供额外保护。
:::

## 和 Spring AI 怎么对照

熟悉 Spring AI 的读者可以把文档加载、转换、向量存储与检索增强分别对应到本章几个职责。对照时优先核实检索发生在哪个环节、过滤条件从哪来、返回对象有没有保留原文位置。框架类名和默认参数不必强行一一对应。

::: details 自测 · 改用向量检索后 A6 被挤到第二位，应该怀疑框架吗？
先检查检索算法是否也变了。保持同一模型、相同文本格式和过滤条件，分别比较 NumPy、向量库和 Retriever 的结果，找出第一个差异。
:::

::: details 面试追问 · 在服务中怎么保留换框架的能力？
定义业务层的检索接口，入参含授权范围、查询与预算，出参含片段键、来源和排序信息。框架适配只在边界进行，共用评测集和权限测试。
:::

## 自己动手

在 PyCharm 中运行 `verify_chain.py`。将问题从 E10086 改为“退的钱什么时候回到银行卡？”。分别运行词法与向量检索。

::: details 展开参考解法与验收结果
词法版本返回空列表。向量脚本将 CASES[2][0] 换成 CASES[5][0] 后，这次实验的首位是 A4。再试打印每段 metadata，确认来源没有在切分中丢失。
:::

**框架与综合实战** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [LangChain 检索架构](https://docs.langchain.com/oss/python/langchain/retrieval) · [递归切块与中文分隔符](https://docs.langchain.com/oss/python/integrations/splitters/recursive_text_splitter) · [LangChain 向量存储](https://docs.langchain.com/oss/python/integrations/vectorstores) · [LangChain 自定义检索器](https://reference.langchain.com/python/langchain-core/retrievers/BaseRetriever) · [Spring AI RAG](https://docs.spring.io/spring-ai/reference/api/retrieval-augmented-generation.html)
