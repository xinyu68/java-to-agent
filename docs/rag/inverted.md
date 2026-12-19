# 中文分词与倒排索引

搜“E10086”时，最想找到带这个错误码的记录。把它拆成字母和零散数字，可能连相近的错误码都召回。开始调检索分数之前，先看看原文与查询究竟变成了哪些词。

## 从正向记录到倒排表

正向记录按编号保存全文。倒排表反过来按词查出现它的文档编号。真实搜索引擎还可以存词频、所在位置等信息，用于相关性排名和短语查询。下面仅保留去重的文档编号。

```text [预期的索引结构]
查询 → A6, A10
超时 → A6
分页 → A10
e10086 → A6
```

## 手写一个适合观察的分词器

英数字和内部连字符保留，连续汉字拆成相邻两个字的组合。它不依赖词典，方便解释误召回，但也会把“订单查询”切出不自然的“单查”。

<<< @/../examples/rag_labs/r16_inverted.py [rag_labs/r16_inverted.py]

```text
['r02-v1', '订单', '单查', '查询']
['A10', 'A6']
['A6']
```

最后一步取交集，要求两词都出现。若取并集，可以增加候选，但需要再排序。只有一个字的查询与已切成双字词的段落可能匹配不上，这也是本篇实验的一个已知限制。

## 对照 Elasticsearch

把原始编号保存在单独的 keyword 字段，便于等值匹配。对用于检索的正文设置文本分析器。排查时分别查看入库文本和查询文本的词项，确认大小写、标点和中文切词约定。已有独立实验索引的读者可以对实际字段调用 Analyze API。

```json [提交给示例索引 _analyze 的请求体]
{"field": "body", "text": "R02-v1 订单查询"}
```

这里没有假设你的 ES 装了中文插件。分词规则不同，实验结果也会不同。改变索引时使用的切词方式后，已有文档的旧词项不会凭空变成新形式。

## 用户粘贴了全角编号，谁负责把它还原

现在输入 `Ｒ０２－ｖ１`。上面的正则只接收 ASCII 字母、数字和连字符以及指定范围的汉字，全角输入会得到空列表。若业务确认全角、半角与大小写等价，可以专门为编号增加一个查找键，保留原始值用于展示。下面从 `unicodedata` 导入 `normalize`，从 `rag.core` 导入与本章同样规则的 `terms`。

<<< @/../examples/try_hybrid.py#code [try_hybrid.py]

在 PyCharm 运行 `try_hybrid.py`，第一行是 `规范化 r02-v1`。NFKC 会折叠兼容字符，先约定哪些形式允许等价，再让入库和查询共用这一步。`R02/v1` 会拆成两段，本例拒绝查找，避免把未知格式默默放宽成只搜前缀。直接用用户整句“帮我查 R02-v1”也会失败，调用方应先提取编号。若编号区分大小写，保留原值走精确查询，切勿直接照搬小写规则。

## ES 怎样分开查编号与正文

假设已有独立实验索引。`owner` 和规范化后的 `code_key` 映射为 `keyword`，`body` 映射为 `text`。问题是“R02-v1 的预售例外是什么”。先拿可信身份和编号限制范围，再让正文匹配“预售例外”。下面给出可在对应实验索引提交的 `_search` 请求体。本章只实测了本地 Python 路径，未运行 ES 集群。

```json [限制候选范围，再对正文打分]
{
  "query": {
    "bool": {
      "filter": [
        {"term": {"owner": "alice"}},
        {"term": {"code_key": "r02-v1"}}
      ],
      "must": [
        {"match": {"body": {"query": "预售例外", "operator": "and"}}}
      ]
    }
  }
}
```

`filter` 中的两个条件都要满足，但不贡献正文相关性分。`term` 要求与已索引词项精确匹配。`match` 会分析查询文本，`and` 要求分析出的词都能匹配。假如正文只写“预售商品不适用”，而“例外”只出现于标题，正文这条限制很可能排掉正确片段。先用 `_analyze` 查看实际词项，再决定要不要把标题也纳入检索。不能为了找回片段移除权限条件。

::: details 自测 · 连续汉字切成双字词，能否推断 Elasticsearch 与教学代码完全等价？
不能。先比较分词器的边界，再看大小写、单字、标点和 CJK 双字过滤器是否同时输出单字。为 `R02-v1`、`Ｒ０２－ｖ１`、`查询` 和 `查` 各留一份词项快照，升级后逐条比较。可查阅 [CJK 双字过滤器](https://www.elastic.co/docs/reference/text-analysis/analysis-cjk-bigram-tokenfilter)、[term 查询](https://www.elastic.co/docs/reference/query-languages/query-dsl/query-dsl-term-query)和[布尔查询](https://www.elastic.co/docs/reference/query-languages/query-dsl/query-dsl-bool-query)。
:::

::: details 自测 · 为什么不要使用会把订单编号转成整数的分析流程？
前导零和连接符可能属于编号语义。把不同编号规范化为同一值，会造成误命中。准确编号最好单独存储。
:::

::: details 面试追问 · 用 ES 排查搜不到的问题从哪里开始？
先看文档是否已写入正确索引和版本，再看字段映射、分词结果、过滤条件、候选得分和刷新时间。不要先改权重。
:::

## 自己动手

在 PyCharm 中运行 `rag_labs/r16_inverted.py`。新增 R02-v10 和 R02-v1 两条记录，用完整编号与 R02 分别查。

::: details 展开参考解法与验收结果
按这里的分析器，完整编号产生各自独立的词项，裸 R02 不会自动命中。若需要查整个系列，显式增加系列字段。
:::

**关键词检索、混合检索与重排序** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [Elasticsearch 文本分析](https://www.elastic.co/docs/manage-data/data-store/text-analysis) · [Elasticsearch BM25](https://www.elastic.co/docs/reference/elasticsearch/index-settings/similarity)
