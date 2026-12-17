# 选择并运行中文向量模型

已经知道如何比较向量，接下来要决定怎样生成它们。先用一条编号、一条口语问法和一条没有答案的问题测试。只看向量维度，很难判断模型能否理解业务中的同义表达。

## 本篇使用的模型

| 角色 | 固定模型 | 输入与输出 |
|---|---|---|
| 编码器 | Xenova/bge-small-zh-v1.5 量化 ONNX | 每段输出一个 512 维单位向量 |
| 重排器 | Xenova/bge-reranker-base 量化 ONNX | 每对问题与材料输出一个相关性分数 |

两者均用 ONNX Runtime 的 CPU 执行器。编码时给短查询加上模型卡中的中文检索前缀，文档只拼标题、换行和正文。使用首位置表示，各行分别归一化。模型文件和分词器版本固定在 `rag/neural.py`，下载前后都可检查 SHA-256。

## 先检查编码结果能不能入库

下面的程序只验证数据形状与质量。使用小矩阵演示，不需要下载权重。

<<< @/../examples/rag_labs/r12_models.py [rag_labs/r12_models.py]

```text
(2, 2)
[[1.  0.8]
 [0.8 1. ]]
```

`keepdims=True` 保留每行的长度列，确保除法按行执行。对角线为 1 表示每个单位向量与自己相似度为 1。

## 在 PyCharm 复现真实实验

1. 按[配套环境说明](../reference#rag)装好普通依赖与选修依赖。只看页面上的实测快照可以跳过这一步。
2. 运行根目录 `fetch_models.py`。首次下载四个文件，共约 321 MB，写入当前用户的模型缓存。仅访问公开模型仓库，不提交你的文档。若网络无法访问，先做前面的矩阵练习。
3. 运行 `run_retrieval.py`。在输出中找到第六题，查看 `vector` 首项。参考运行得到 A4，余弦约 0.624。硬件和量化实现可能引入细小差异。
4. 找到 `Models.encode`，调试时核对十篇文档的形状 `(10, 512)`。移除查询前缀只改变一个因素，再比较排序。

## 线上向量接口怎么替换

已有授权的服务可通过 SDK 请求 `client.embeddings.create(model=name, input=texts)`。按返回项的 index 对齐文本，记录模型名、维度、批次、用量和请求错误。云端与本地的评测题目要一致。外发资料之前先确认授权与费用，本篇没有向在线向量接口发送样本。

::: details 自测 · 向量维度不一致时把短的补零能用吗？
补零不能让两种模型共享语义空间。应找出产生不一致的版本，按目标模型重新生成受影响的向量。
:::

::: details 面试追问 · 更大的模型一定适合知识库吗？
固定授权范围和题集，比较中文语义、编号召回、首轮加载与持续运行的延迟、每批向量占用和费用。记录正确题和失败题各一条。
:::

## 自己动手

在 PyCharm 中运行 `rag_labs/r12_models.py`。依次传入零向量、三维向量和包含 NaN 的行。

::: details 展开参考解法与验收结果
用 `unit([[0,0]], 2)` 应命中零向量分支。三维输入和 `[[float("nan"),1]]` 应命中第一处 ValueError。
:::

**Embedding 与向量检索** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [BGE 中文模型卡](https://huggingface.co/BAAI/bge-small-zh-v1.5) · [量化编码器](https://huggingface.co/Xenova/bge-small-zh-v1.5) · [量化重排器](https://huggingface.co/Xenova/bge-reranker-base) · [ONNX Runtime Python](https://onnxruntime.ai/docs/api/python/api_summary.html) · [向量接口](https://developers.openai.com/api/docs/guides/embeddings)
