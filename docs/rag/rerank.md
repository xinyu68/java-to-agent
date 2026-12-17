<script setup>
import RagLab from '../.vitepress/theme/RagLab.vue'
</script>

# 用 Cross-Encoder 重排序

混合检索后有六篇候选。我们可以用更贵的模型逐一读“问题和这篇材料”，判断两者是否真的匹配。这样做的前提是正确材料已经进入候选池。

## 两种编码方式

**双编码器 Bi-Encoder** 分别编码问题和文档。文档向量可以提前保存，在线只需要生成一次问题向量。**交叉编码器 Cross-Encoder** 将问题和文档作为一对输入，让两边的词一起参与注意力计算，得到这对输入的分数。换个问题需要重新打分。

本篇使用 BGE reranker base 量化版，取原始单个 logit，由高到低排序。分数可以是负值，不能把它当成通用概率。

## 在同一批候选内调整顺序

这里截取第三题中三个真实候选，使用保存到四位小数的实测分数。完整实验对六条候选打分。

<<< @/../examples/rag_labs/r20_rerank.py [rag_labs/r20_rerank.py]

```text
融合 ['A3', 'A1', 'A5']
重排 ['A1', 'A3', 'A5']
```

原来的首位讲重复扣款，调整后 A1 说明普通订单的到账时间。本题按普通虚拟商品标注。如果实际问的是物流，需要重新确认商品性质，不能凭排序断定交易状态。

## 在 PyCharm 看一次真正的打分

准备好[两个本地模型](./models)，运行 `run_retrieval.py`。在 `rag/neural.py` 的 `Network.run` 放断点，比较编码器和重排器拿到的输入。编码器一次处理一段，重排器收到问题和候选组成的一对，分词器负责加入特殊标记。脚本按需传入模型声明的字段，避免为不支持的图传入额外参数。

## 再看一种失败

<RagLab mode="ranking" :sample="7" />

第八题没有寄送范围的规定。重排首位变成 A5，得分依然很低。它描述包裹运输，却没有说明能否寄发票到国外。即使总能产生第一名，也要保留拒答路径。本实验不足以确定统一阈值。

## 控制代价

单条打分次数大致随候选数线性增加。用同一问题集对比不同候选数、批处理和输入上限。特别查看长文末尾的例外是否被截掉。

::: details 自测 · 对十万篇文档全部做一次重排会怎样？
每个问题都要对大量文本对运行模型，在线代价很高。先用轻量检索缩小范围，再对有限候选做精排。
:::

::: details 面试追问 · 精排分数为负能否统一拒答？
本篇第四题最相关的 A3 原始分数也小于零。阈值需要结合模型、语料和无答案题标定，另外记录漏答率。
:::

## 自己动手

在 PyCharm 中运行 `rag_labs/r20_rerank.py`。从 before 和 scores 中一起删掉 A1 对应的元素。

::: details 展开参考解法与验收结果
输出中不会再出现 A1。只删除一个列表的元素时 zip 的 strict=True 会抛出 ValueError，防止文档和分数悄悄错位。
:::

**关键词检索、混合检索与重排序** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [先检索再重排](https://sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html) · [BGE 重排模型卡](https://huggingface.co/BAAI/bge-reranker-base) · [量化重排器](https://huggingface.co/Xenova/bge-reranker-base)
