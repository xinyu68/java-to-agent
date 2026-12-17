# 用 LangChain 组合检索流程

前面已经亲手写过分词、BM25、向量检索和证据检查。现在把它们放到 LangChain 里。目标是更换实现时保留同一份输入、同一套权限判断和同一批验收题。

## 把框架对象对应到已有代码

| 对象 | 做什么 | 和前面哪一步对应 |
|---|---|---|
| Loader | 从文件或其他来源读出内容 | 第 5 章解析 |
| Document | 在 page_content 放正文，在 metadata 放来源 | 第 9 章元数据 |
| TextSplitter | 将文档拆成具有来源信息的片段 | 第 7 章切块 |
| Embeddings | 分别提供问题和文档向量 | 第 12 章编码 |
| VectorStore | 存储向量并提供相似检索 | 第 13、14 章 |
| Retriever | 以问题为输入，返回一组 Document | 第 18 章多路检索 |
| Runnable | 用统一调用方式组合检索与后处理 | 第 22 章组织证据 |

## 保持 BM25 不变，只替换调用方式

本例从 `rag/cases.py` 取出 Alice 在指定日期可读的十条短材料。A6 标题包含 E10086。先猜测返回值是文档、编号还是自然语言。

<<< @/../examples/verify_chain.py [verify_chain.py]

```text
['A6']
```

`LocalRetriever` 覆写检索方法。列表内部的临时行号用于找回对象，返回前通过 metadata 取回原始编号。`search | RunnableLambda(...)` 表示前一步返回的文档列表交给下一步提取来源 ID。只运行 `search.invoke(query)` 就能查看未被转换的 Document。

这里的材料短于窗口，正文不需要实际拆成多段。真实文档被切开后，子段还需要独立位置，否则只保留父文档 ID 会让两段引用无法区分。这个检索器提前过滤了固定用户数据，不要作为所有用户共用的全局对象。

## 再替换为向量存储

准备好[本地模型](./models)后，运行根目录 `chain_vectors.py`。它把第五篇已有的编码方法适配到 Embeddings，文档编码不加前缀，查询编码加检索前缀。示例把已授权材料放进内存向量库，再查询第三题。

::: details 查看可运行的向量检索版本
<<< @/../examples/chain_vectors.py [chain_vectors.py]
:::

```text [本机实测前三名]
['A1', 'A3', 'A5']
```

与 [NumPy](./topk) 和 [pgvector](./pgvector) 的顺序一致。内存向量库在进程结束后消失，适合核对接口与数据流。将检索器接到模型前，继续执行预算、引用和无依据检查。应用自己的数据权限不会因使用框架自动生效。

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
